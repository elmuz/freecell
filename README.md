# FreeCell Solitaire Web App

A self-contained FreeCell game: a tested Python rules engine behind a FastAPI
API, and a dependency-free JavaScript table in the browser. No build step, no
npm packages, no external assets — only the deck you already know.

## Features

- **Full FreeCell rules** — deals, single cards, multi-card stacks, foundations
- **Table that fits** — the board scales to the window; 8 columns always fit,
  from a 390 px phone in portrait to 4K. Card faces are vector (SVG), so they
  stay sharp at any size.
- **Drag with Pointer Events** — mouse, touch and pen; a lifted stack follows
  the pointer, legal piles highlight, illegal drops snap back
- **Click-to-move** — click a card and every legal landing lights up (the
  destination *card*, free cells and foundations), click one to move; click the
  card or the felt again to cancel. A double-click sends it home.
- **Double-click** — foundation, then the column with the longest valid run
  it would extend (an empty column only if nothing else fits, and the nearest
  column breaks ties), then a free cell (free cells are the last resort)
- **Animated transitions** — FLIP card flights, deal animation, auto-play
  cascade; respects `prefers-reduced-motion` and an in-app toggle
- **Windows-style chrome** — menu bar, toolbar, status bar with game number,
  moves and elapsed time, statistics, select-game dialog, help
- **Reproducible deals** — every deal is a seed, so `Game #42` is always the
  same layout and can be replayed or shared
- **Resume after reload** — the position and clock are saved locally
- **Undo / redo as user actions** — one `Ctrl+Z` undoes a move *and* the
  auto-play cascade it triggered
- **Auto-play** — safe cards go home automatically (toggleable)
- **Hint** — highlights a concrete recommended move, not an essay
- **Keyboard playable** — cursor navigation, shortcuts, screen-reader labels
- **Auto-resolve** — when no decisions remain, the game finishes itself

Tests: 166 backend + 43 frontend unit tests, plus a 36-check browser harness
that measures real geometry and drives real input.

## Quick start

```bash
uv sync --group dev        # dependencies
make run                   # http://localhost:8000
```

```bash
make test                  # backend (pytest) + frontend (node:test)
make visual-check          # headless Chromium geometry + interaction audit
make lint format type-check
```

The visual check writes screenshots to `.artifacts/ux/` (git-ignored). It is a
dev-only tool: `uv run --with playwright python scripts/visual_check.py`.

## Controls

| Action | Mouse | Keyboard |
| --- | --- | --- |
| Select a card / stack | click | arrows + `Enter` |
| Move | click a highlighted pile | `Enter` on the focused pile |
| Cancel the selection | click the card again, or the felt | `Enter` again / `Esc` |
| Send home (smart move) | double-click | `Space` |
| Undo / redo | toolbar | `Ctrl+Z` / `Ctrl+Y` or `Ctrl+Shift+Z` |
| New game / restart deal | menu | `F2` / `F3` |
| Hint | toolbar | `H` |
| Focus column / free cell | — | `1`–`8` / `A`–`D` |
| Help | menu | `?` |
| Send to free cell / foundation | right-click | — |

## Deals, saves and statistics

- **Game number** — shown in the status bar. `Game → Select game…` deals that
  exact layout; the same number always produces the same cards.
- **Resume** — the position, game number and elapsed time are saved in
  `localStorage` after every action, and restored when you reload.
- **Statistics** — games played/won, win rate, current and best streak, stored
  locally. `Game → Statistics…`.
- **Options** — auto-play, animations, sounds and high contrast.

## API

All endpoints return JSON. The server is the source of truth; the browser
mirrors the rules only to highlight legal targets instantly.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/deal` | New deal; body `{"seed": N}` optional |
| POST | `/api/move` | Validate and apply a move |
| POST | `/api/undo` | Undo the last user action |
| POST | `/api/redo` | Redo |
| POST | `/api/reset` | Back to the initial deal |
| GET | `/api/state` | Current state |
| GET | `/api/hint` | One concrete recommended move |
| POST | `/api/restore` | Restore a saved position |
| GET | `/api/check-win` | Win flag |
| GET | `/api/can-auto-resolve` | Can the game finish itself? |
| POST | `/api/auto-resolve` | Finish the game |
| GET | `/api/can-partial-resolve` | Is a safe foundation move available? |
| POST | `/api/partial-resolve` | Play all safe foundation moves |
| GET | `/api/solvability-status` | Position assessment |
| GET | `/api/solvability-path` | DFS horizon search |

A move request:

```json
{"source_type": "tableau", "source_idx": 3, "target_type": "tableau",
 "target_idx": 5, "num_cards": 2, "auto_play": true}
```

The response is the new state plus `moves`: every internal step taken, in order,
each with `card_ids` and an `auto` flag. The UI animates that list, and a single
undo reverts all of it.

## Project layout

```
main.py                    FastAPI app: Card, GameState, rules, API, static files
tests/                     Backend tests (166)
frontend/
  index.html               App shell: menu bar, toolbar, board, status bar, dialogs
  css/app.css              All styling and CSS variables
  js/
    app.js                 Bootstrap and event wiring
    core/                  Pure, testable modules
      rules.js             FreeCell rules (mirror of the engine, for feedback)
      cards.js             SVG card faces and labels
      layout.js            Board geometry from the viewport and column heights
      store.js             State, selection, undo/redo, settings, session
      api.js               fetch wrapper
      settings.js          localStorage: settings, stats, saved session
    ui/
      board.js             Piles, cards, FLIP animation, pointer drag
      chrome.js            Menu bar, toolbar, status bar, dialogs
      input.js             Keyboard shortcuts and cursor navigation
      sound.js             Synthesised sounds (Web Audio, no files)
    tests/                 Frontend unit tests (43, node:test)
scripts/visual_check.py    Headless-Chromium geometry + interaction audit
docs/                      Architecture and the UX overhaul plan
```

## Documentation

| Document | Contents |
| --- | --- |
| [docs/index.md](docs/index.md) | Documentation index |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Layers, data flow, rendering and drag design |
| [docs/UX-PLAN.md](docs/UX-PLAN.md) | The overhaul plan, phases and their verification |

## License

MIT — see [LICENSE](LICENSE).
