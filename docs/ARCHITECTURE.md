# FreeCell Architecture

## Overview

Two layers, one authority:

- **Engine** (`main.py`) — cards, rules, undo history, auto-play, hints,
  solvability analysis, HTTP API.
- **Table** (`frontend/`) — pure JavaScript modules plus a DOM layer. No
  framework, no build step, no runtime dependency.

The browser never decides that a move is legal; it asks the server. It does
*duplicate* the rules locally (`core/rules.js`) so it can highlight legal
targets and reject impossible drops without waiting for a response.

## Backend

```
Card                 suit, rank, colour, id ("hearts-Q")
GameState            free_cells[4], foundations[4], tableau[8],
                     _history/_redo_stack (full snapshots),
                     last_moves (the step log of the current action),
                     game_number / seed
```

### Seeded deals

`deal(seed)` shuffles with `random.Random(seed)`, so the seed *is* the Windows
style "Game #": the same number always produces the same layout. `POST /api/deal`
accepts an optional `{"seed": N}`; no body means a random game number in
1…1,000,000.

### Move log and atomic undo

`move_card()` records every mutation in `last_moves`
(`source_type/source_idx/target_type/target_idx/card_ids`). The move endpoint
runs the user's move, then the automatic Ace/Two cascade (`partial_resolve`)
and, when no decisions remain, the finish (`dummy_resolve`), and returns the
whole list as `moves` with `auto: true` on the follow-ups. The cascade is narrow
on purpose: every card above a Two is the player's call.

Each mutation pushes one snapshot. The endpoint records `len(_history)` first and
then calls `collapse_history(mark)`, which keeps only the snapshot from *before
the first* mutation. Result: one `Ctrl+Z` reverts the move and its cascade.

### Concurrency and persistence

There is no shared state to protect: `GameState` instances are created per
request and thrown away. The server holds no board, no lock and no session; the
client sends `{seed, steps}` and the engine replays it (`_replay`), validating
every step through `move_card`. Two tabs, two browsers and two replicas are
therefore independent by construction rather than by discipline.

The client keeps the reference (deal + action list) in `sessionStorage` and the
elapsed clock with it, so a reload - or a container restart - resumes exactly.
Settings and statistics stay in `localStorage`: they belong to the person, the
session belongs to the tab.

### Records (optional)

`records.py` is the one place that writes to disk: a small SQLite file behind
`FREECELL_DB`. It stores no game. A row is a seed plus the winning action list,
so the stored verdict can always be recomputed; the module never decides
whether a result counts. That is `POST /api/results`, which replays the list
through the same `_replay`/`move_card` path as every other endpoint and refuses
anything that is not a won position. Moves are therefore verified; the clock is
the client's report and ranks nothing.

The database is optional at every layer: no path means `RecordsDisabled` and the
app behaves exactly like 2.0.0, a broken path means a clean `503` on the four
records endpoints, and no game endpoint touches it. With records enabled the
SQLite file is the only shared state, so the deployment is one replica again;
see [DEPLOYMENT.md](DEPLOYMENT.md#records-opt-in).

### Analysis

`solvability_status()` reports deadlocks, buried same-suit cards and blocked
cards, with an optional DFS horizon search (`has_solvability_path`). `suggest_move()`
returns one concrete move for the Hint button: safe foundation move first, then
a stack move that shortens or empties a column, then parking a card that covers
an Ace, then any legal move.

## Frontend

```
app.js            bootstrap + event wiring
core/rules.js     legality, stack runs, capacity, legal targets, smart target
core/cards.js     SVG card faces (viewBox 0 0 100 140) and aria labels
core/layout.js    pure geometry: card size, gutters, stack strip, pile positions
core/store.js     state, selection, actions, settings, stats, session, events
core/api.js       fetch wrapper with typed errors
core/settings.js  localStorage (settings, statistics, saved session)
ui/board.js       piles, cards, FLIP, deal animation, pointer drag, focus cursor
ui/chrome.js      menu bar, toolbar, status bar, dialogs, time
ui/input.js       keyboard shortcuts and cursor navigation
ui/sound.js       Web Audio blips (no asset files)
```

### State flow

```
user gesture ──► board ──► store ──► api ──► FastAPI
                                  │
        store emits 'state'  ◄────┘
                │
        board.render(state)  (capture rects → layout → move cards → FLIP)
        chrome.update(state)
```

`Store` extends `EventTarget` and emits: `state`, `selection`, `moved`, `dealt`,
`restored`, `invalid`, `hint`, `win`, `busy`, `settings`.

### Geometry

`computeLayout({vw, vh, columnLengths})` picks the largest card width that keeps
eight columns and the tallest stack inside the viewport, then returns pile
positions, the stack strip and the board size. `Board.applyLayout()` writes it
to `--card-w`, `--card-h`, `--strip` and absolute pile coordinates. Nothing else
sets a pixel size, which is why the board fits 390×844 and 2560×1440 with the
same code.

The face-up row is not eight even slots over the eight tableau columns: it is
two groups of four (free cells | foundations). Cards inside a group sit at
`gapIn` (0.6 of the column gap) and the space that frees up becomes `groupGap`
between the groups, so the pairs read as groups while the outer edges stay
flush with the first and last column.

The stack strip is bounded on both sides: at most 30 % of the card height (a
wider fan only wastes height), and at least `CORNER_INDEX_H` — about 22 %,
exported by `core/cards.js` right next to the corner-index geometry it
describes — so a covered card always exposes the whole index, rank *and* suit.
When the tallest column does not fit, the card shrinks; the fan is only
squeezed past that floor by the last-resort branch for viewports that cannot
hold even `MIN_CARD_W`.

Sizing the card from the viewport width alone is what made the board look
zoomed on a wide, short window: the cards grew to fill the width while the fan
collapsed to 10 % of the card height, so every covered card showed a clipped
rank and no suit at all.

### Rendering and FLIP

One reusable element per card id (52 total). On a state change the board
measures every card rect, re-parents and re-positions the elements, then
animates each moved card from `translate(dx, dy)` back to zero. Because the
elements survive the update, the animation is a pure transform and the card
identity (focus, ARIA) is stable. New deals skip FLIP and run a staggered
deal animation from the deck area instead.

### Drag and selection

Pointer Events only: `pointerdown` records a candidate, movement past 5 px lifts
the stack into a floating layer, `pointermove` hit-tests the pile under the
pointer (`elementFromPoint`) and highlights legal targets, `pointerup` either
commits the move, animates the card back (invalid target) or, if the pointer
never moved, is treated as a click. `pointerup` click handling is what makes
click-to-move and drag coexist without the classic `mousedown`/`click` conflict.

Selection lives in the store: clicking a card records `{pile, cardIndex,
numCards}`; legal targets are derived with `legalTargets()`. Clicking the same
card again (or the felt) clears the selection, exactly like `Esc`; a deliberate
double-click — same card, under 350 ms — calls `smartTarget()`: foundation,
then the tableau column that already holds the longest valid run the cards
would extend (a two-card run beats a lone card, a lone card beats an empty
column; distance only breaks ties), then a free cell. Free cells are last
because parking a card there spends a resource. `Space` performs the same smart
move from the keyboard, since `Enter` now toggles the selection.

Every legal landing is drawn: an empty pile lights its dashed slot, and an
occupied pile lights the *top card* (`.card.legal-target`), because a non-empty
pile hides its slot. The same set stays visible for the whole drag.

### Motion policy

`settings.animations` and `prefers-reduced-motion` gate every animation. The
deal animation puts `#table.animating` on the board, which disables card hit
testing until the last animation finishes — otherwise a click could land on a
card at a position it no longer occupies.

## Testing

| Layer | Tool | What it proves |
| --- | --- | --- |
| Engine | pytest (241) | rules, move log, action grouping, replay validation, hints, analysis |
| Pure JS | node:test (70) | rules mirror, pip geometry, layout fit, store behaviour, records helpers |
| Browser | `scripts/visual_check.py` (62) | real geometry at four viewports, click-to-move, drag, shortcuts, hint, reload/resume, animation, records UI, no console errors |
| Protocol | `tests/test_stateless_api.py` | no shared board, forged lists refused, caps, rate limit, headers |
| Records | `tests/test_records*.py` | opt-in, schema, identity, idempotence, ranking, verified submission, degradation |

The browser audit exists because the previous suite asserted on source text and
passed while the board rendered 28 of 52 cards off-screen.

## Runtime and deployment

One process, one port, no storage (unless records are enabled). `main.py` mounts `frontend/` with
`StaticFiles(directory="frontend")`, **relative to the working directory**, so
the image runs with `WORKDIR /app` and the `frontend/` tree next to `main.py`.

State that must not be duplicated:

- nothing about a game: each request builds its own `GameState` via `_replay`,
  so replicas are interchangeable;
- the records database, when enabled — one SQLite file, one writer, one
  replica. This is the only piece of shared state in the system and it is
  opt-in.

Without records the server persists nothing: position, clock and statistics
live in `localStorage`/`sessionStorage` and are re-posted to `/api/restore` on
load, which is why a container restart costs nothing but in-flight requests.

See [DEPLOYMENT.md](DEPLOYMENT.md) for tags, container stations and upgrades.
