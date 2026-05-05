# FreeCell Web App Architecture

## Overview
Self-contained FreeCell web application with Python backend and Svelte frontend. No runtime external requests; all dependencies are bundled locally.

## Tech Stack
### Backend
- Python 3.12+ (managed via uv)
- FastAPI: Serve static frontend files, optional game logic API (in-memory state, no database)
- Uvicorn: ASGI server

### Frontend
- Vanilla JavaScript (ES6+): Custom elements for components, no framework/build tool required
- CSS Transitions/Animations: For card drag/stack transitions
- Node.js built-in `node:test`: For component testing (no npm required)
- All code is static, no external requests, no build step needed

## Component Hierarchy
```
frontend/
├── index.html          # Entry point
├── css/
│   └── style.css       # Global styles, board layout, card styling
├── js/
│   ├── components/
│   │   ├── Card.js        # Custom element: <game-card>
│   │   ├── TableauColumn.js # Custom element: <tableau-column>
│   │   ├── FreeCell.js     # Custom element: <free-cell>
│   │   ├── Foundation.js   # Custom element: <foundation>
│   │   └── Board.js        # Custom element: <game-board>
│   ├── state/
│   │   └── gameState.js    # Game state management (singleton)
│   ├── app.js             # Entry point, initializes board
│   └── tests/
│       ├── card.test.js    # Card component tests
│       ├── tableau.test.js # Tableau stacking tests
│       └── dnd.test.js    # Drag-and-drop tests
```

## Data Models
### Card (JavaScript Object)
```javascript
/**
 * @typedef {Object} Card
 * @property {string} id - Unique ID (e.g., "hearts-A")
 * @property {string} suit - 'hearts' | 'diamonds' | 'clubs' | 'spades'
 * @property {string} rank - 'A' | '2' | ... | 'K'
 * @property {string} color - 'red' | 'black' (derived)
 * @property {boolean} isFaceUp - Whether card is face up
 */
```

### GameState
```javascript
/**
 * @typedef {Object} GameState
 * @property {(Card|null)[]} freeCells - 4 slots, null = empty
 * @property {Card[][]} foundations - 4 arrays (one per suit), ascending A-K
 * @property {Card[][]} tableau - 8 arrays (tableau columns)
 */
```

## Drag-and-Drop Approach
- Use native HTML Drag and Drop API (no third-party libraries)
- Drag data: `dataTransfer.setData('text/plain', cardId)` for single cards; `JSON.stringify(stackIds)` for stacks
- Drop targets: FreeCell, Foundation, TableauColumn custom elements
- State updates on drop: Move card/stack from source to target (no validation for POC)

## State Management
- Singleton `gameState` object in `js/state/gameState.js`
- DOM updates via custom element lifecycle methods (`connectedCallback`, `disconnectedCallback`)
- Event-driven updates: Dispatch/follow custom events (e.g., `card-dragged`, `card-dropped`)

## Testing Strategy
### Frontend Tests
- Use Node.js built-in `node:test` runner
- Use `jsdom` for DOM simulation (install via minimal local setup if needed, or test in browser)
- Test cases:
  - Card component: Correct rank/suit rendering, color, no visibility issues
  - TableauColumn: Correct card stacking offsets (~30px per card)
  - DnD: Programmatic drag/drop events, state updates

### Backend Tests
- Pytest for FastAPI static file serving

## Build & Run Instructions
1. Install Python dependencies: `uv sync`
2. (No frontend build step: vanilla JS, no npm required)
3. Run backend: `uv run uvicorn main:app --reload`
4. Access app at `http://localhost:8000` (backend serves static frontend files)
