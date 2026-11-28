# UX / Visual Overhaul Plan

Status: **implemented** — all seven phases landed in this working tree.
Baseline commit: `a2e87ce`. Every claim below is reproducible with
`uv run --with playwright python scripts/visual_check.py` and `make test`.

## 1. Where the project is today

Backend (`main.py`, 1337 lines) is in good shape: 156 tests pass, the rules engine is
solid, and there is a long list of analysis endpoints (solvability, partial resolve,
DFS path search). The weak half is the presentation layer.

Verified baseline at 1440×900 (`scripts/visual_check.py` → 7 failures):

| Check | Result | Evidence |
|---|---|---|
| Fits the viewport | FAIL | page is 1744×1166 px at 1440×900 |
| All cards on screen | FAIL | 28 of 52 cards clipped/off-screen |
| Columns don't overlap | FAIL | 7 of 7 adjacent pairs overlap (cards 180 px wide, columns 137 px) |
| Click selection visible | FAIL | 0 highlighted nodes |
| Click source → click target moves | FAIL | no such flow exists |
| `F2` new game | FAIL | shortcut not implemented |
| Mouse drag moves a card | FAIL | native HTML5 DnD, not usable end-to-end |

Root causes, not symptoms:

1. **Every dimension is a hardcoded pixel value.** `Card.js` `:host{width:180px;height:252px}`,
   the same in `FreeCell.js` and `TableauColumn.js`, `gap:36px` in `Board.js`, card face
   typography in absolute px (26/30/96 px). Nothing can shrink, so the board is wider
   than any laptop. The tableau uses `display:flex` + `justify-content:center`, which
   shrinks each column to 137 px while its 180 px cards overflow — hence the horizontal
   overlap.
2. **Tableau offset is a constant** (`cardOffset = 70`). No compression as a column grows,
   so the 7th card is already below the fold on a 900 px-tall window.
3. **Drag-and-drop is native HTML5 DnD**, with drag data written by two competing
   listeners: `Card.js` writes a plain card id, then `TableauColumn.js` overwrites it from
   a `setTimeout(..., 0)` callback. If the timeout loses the race, the drop handler's
   `JSON.parse` throws and the move is silently dropped. Foundation cards are disabled
   with `pointer-events:none` so they can never be picked up. There is no drag ghost, no
   legal-target feedback, no snap-back, no touch support.
4. **No animations.** The only transitions are a 0.2 s `top` on column cards and a
   box-shadow. Cards teleport. Auto-resolved foundation cards appear out of nowhere.
5. **No feedback for invalid moves.** A failed move logs to the console and flashes a
   status string; the card never moves, so the user cannot tell whether the drag failed
   or the app ignored it.
6. **Selection is decorative.** `selectionState` highlights cards, but nothing consumes
   the selection: clicking a destination does nothing. Either implement click-to-move or
   remove the whole module.
7. **Feature parity with Windows FreeCell is thin**: no game number, no restart-deal, no
   menu bar, no stats, no time/move counter, no auto-play toggle, no keyboard card
   navigation, no right-click menu, no persistence across reload, no hint highlight.
8. **Test suite cannot see any of this.** The 112 "frontend tests" read source files and
   assert on substrings. They pass while the board is unusable.

## 2. Target design

Keep the Python engine as the single source of truth (it is tested and correct). Rewrite
the presentation layer only.

### 2.1 Rendering

- **Drop shadow DOM.** One app root, plain DOM, absolute/flex positioned cards. Shadow
  roots are why every event needs `composedPath()`, why drag data is written twice, and
  why Playwright needs a recursive walker.
- **Card face as inline SVG** with a `viewBox` (e.g. `0 0 100 140`), so one card component
  scales from 40 px (mobile) to 200 px (4K) with crisp pips. Replaces the absolute-px
  corner/pip/face-letter CSS that cannot scale.
- **CSS custom properties** `--card-w`, `--card-h`, `--gap`, `--col-gap` set on the board
  from one `resize()` calculation: card width = largest size that fits 8 columns plus
  gutters in the viewport. Single source of truth for geometry.
- **Dynamic tableau offset**: `min(base_offset, available_height / max_cards)` with a
  minimum visible strip of `CORNER_INDEX_H` of the card height (~22 %), taken from the
  card face geometry so rank and suit are always readable. If the column still does not
  fit, shrink the card — never the index.
- Keep the Windows look: felt green with a subtle noise/vignette, bevelled toolbar
  buttons, `Segoe UI`/`Tahoma`, the classic card back pattern.

### 2.2 Interaction

- **Pointer Events only** (`pointerdown/move/up` + `setPointerCapture`). One code path for
  mouse, touch and pen. A floating drag layer renders the picked-up stack with a slight
  offset and shadow, and the source card is hidden (not a translucent native ghost).
- **Legal target highlighting** on pickup; invalid targets are dimmed.
- **Snap-back animation** on invalid drop plus a shake and a status message.
- **Click-to-move**: click a card to select, legal destinations light up, click one to
  move. Click the selected card again to send it to a free cell/foundation. `Esc` cancels.
- **Double-click**: foundation if legal, else the column with the longest valid run it
  would extend (empty column last, distance only as a tie-break), else a free cell.
- **Keyboard**: arrows move a focus cursor between cards, `Enter`/`Space` picks up and
  drops, `1`–`8` focus columns, `A`–`D` free cells, `Esc` cancels, `F2` new game,
  `Ctrl+Z`/`Ctrl+Y` undo/redo, `H` hint, `?` help, `Ctrl+A` auto-play toggle.
- **Right-click** a card for "send to free cell" / "send to foundation".

### 2.3 Motion

- **FLIP animation** for every state change: measure card positions before and after
  re-render, then animate `transform` from old to new. One generic helper covers moves,
  auto-play, undo and dealing.
- Deal animation: cards fly from the deck area to their columns row by row.
- Auto-play cascade: cards leave the tableau one at a time (Windows does this), not as a
  single jump.
- Win: foundation cards bounce, then the modal.
- `prefers-reduced-motion` and an in-app "Animations" toggle; a global speed factor.
- Optional WebAudio-generated card sounds (no asset files), off by default.

### 2.4 Windows FreeCell feature parity

Menu bar `Game | Options | Help` plus the toolbar:

- Game #N + "Select Game…" dialog (seeded deal, reproducible), Restart deal (`F3`),
  New game (`F2`), Undo, Hint, Auto-play toggle, Stats (played/won/win %, streak),
  Options (animations, sounds, high contrast), Help/keybindings overlay.
- Status bar: game number, moves, elapsed time, current message.
- Persist the game (seed + move list) and stats in `localStorage`; resume on reload.
- Title shows `FreeCell — Game #N`.

### 2.5 Backend changes (keep API-compatible where possible)

1. `POST /api/deal {seed?: int}` and `GET /api/deal/{number}` — deterministic deals.
2. `POST /api/move` returns `{state, moves: [...]}` where `moves` is the ordered list of
   *every* change caused by the action (user move + auto-play cascade), each with source,
   target, and card ids. Frontend animates the list; undo becomes one atomic step.
   Today auto-resolve issues 2–3 extra round trips and pollutes the undo history.
3. `GET /api/hint` → a concrete recommended move `{source, target, reason}` (the current
   hint returns a solvability essay and no move).
4. Optional auto-play setting stored per session instead of always-on.
5. Remove the `print()` debug spam in `move_card()`; keep structured logging behind
   `--debug`.
6. Split `main.py` into `freecell/engine.py`, `freecell/solvability.py`, `freecell/api.py`.
7. Guard the singleton `game` with an `asyncio.Lock` (concurrent requests from auto-resolve
   + user move can interleave today).

## 3. Ordered work plan

Each phase ends with `make test` green and `scripts/visual_check.py` better than before.
Phases 1–2 are the ones that fix the "unusable" part; 3+ are the "feels native" part.

### Phase 1 — Layout and card rendering (highest value, no logic changes)
- [x] Replace the six custom elements with plain DOM modules (`ui/board.js`, `ui/card.js`, …).
- [x] SVG card faces; verify rank/suit/pip counts for all 52 cards.
- [x] CSS-variable geometry + `fitBoard()` on resize; 8 columns always fit.
- [x] Dynamic tableau overlap with a minimum visible strip.
- [x] The fan minimum is the corner index, not a percentage: `CORNER_INDEX_H` from
      `core/cards.js` (~22 % of the card) drives `stripMin`, and the card shrinks rather
      than the fan. Fixed after the 1366×768 / 1280×720 windows showed covered cards with
      a clipped rank and no suit; guarded by `layout.test.js` and the
      "covered cards expose rank and suit" check in `scripts/visual_check.py`.
- [x] Responsive check at 1280×720, 1440×900, 1920×1080, 390×844 (mobile portrait).
- [x] Acceptance: `visual_check.py` layout section 4/4 PASS at every viewport; no
      horizontal or vertical scrolling; every card fully visible; at least 20 cards in a
      column still render on screen at 900 px height.

### Phase 2 — Interaction rewrite
- [x] Pointer-event drag with floating stack, legal-target highlighting, snap-back.
- [x] Click-to-move; `Esc` cancels.
- [x] Keyboard navigation + shortcuts (`F2`, `Ctrl+Z/Y`, `H`, arrows, `Enter`, `1–8`, `A–D`).
- [x] Invalid-move feedback (shake + status), no console-only errors.
- [x] Delete `selectionState.js` (fold into the interaction controller).
- [x] Acceptance: mouse and touch drags move cards; the drag "in progress" screenshot shows
      a lifted card; an invalid drop returns the card to its origin; `visual_check.py`
      interaction section PASS.

### Phase 3 — Backend move log (needed by animation)
- [x] `/api/move` returns the ordered move list, including auto-play steps.
- [x] Undo/redo work on user-level transactions, not individual auto-play steps.
- [x] `/api/deal?seed=N`, `/api/hint` returning a concrete move.
- [x] Tests for the new response shape; keep the old fields in the payload.
- [x] Acceptance: one user move that triggers three auto-plays animates all four cards,
      and a single `Ctrl+Z` restores the pre-move layout.

### Phase 4 — Motion and feel
- [x] FLIP helper + deal animation + auto-play cascade + win cascade.
- [x] Reduced-motion and animation-speed options.
- [x] Optional card sounds.
- [x] Acceptance: video-like frame capture shows a card mid-flight between source and
      target (screenshot at 50 % of the animation); reduced-motion run shows zero
      transform animations.

### Phase 5 — Windows parity chrome
- [x] Menu bar, game number, restart, select-game dialog, stats, options, help overlay.
- [x] Status bar with moves/time; title `FreeCell — Game #N`.
- [x] localStorage save/resume + stats.
- [x] Acceptance: reload resumes the exact position; game #42 deals the same layout
      twice in a row; every menu item is reachable and has a keyboard shortcut.

### Phase 6 — Accessibility and mobile
- [x] Roles/labels on cards and piles, `aria-live` move announcements, visible focus ring.
- [x] High-contrast theme.
- [x] Touch: long-press to pick up, tap to drop, no accidental page scroll.
- [x] Acceptance: full game playable with the keyboard only; axe-core (via Playwright)
      reports no serious violations.

### Phase 7 — Docs and tests
- [x] Replace the source-grep frontend tests with Playwright-driven tests under
      `tests/visual/` (geometry, interaction, and a few golden screenshots).
- [x] `make visual-check` target; CI job (optional, headless Chromium only).
- [x] Update README, AGENTS.md, docs/ARCHITECTURE.md.

## 4. Verification capability (what an agent can and cannot do here)

Can do, proven in this repo:
- Rasterize the app headless and look at the PNG (see `01-initial.png` baseline).
- Measure real geometry: overflow, off-screen cards, column overlap, card sizes.
- Drive real clicks, double-clicks, key presses; read server state to confirm the effect.
- Capture mid-animation frames and pixel-diff consecutive frames (a card that animates
  changes pixels between t=0 and t=200 ms; a card that teleports does not).
- **Pointer-event** drags are fully simulatable (`mouse.down/move/up`).
- Native **HTML5 DnD cannot** be simulated reliably (verified: identical state before and
  after a mouse drag). This alone is a reason to move to pointer events.

Cannot do: judge taste. Screenshots have to be reviewed by a human; the harness can only
enforce objective properties (fits, not clipped, does not overlap, animates, responds).

## 5. What not to do

- Do not "fix" the layout by lowering the card size to 100 px: the absolute-px card face
  (96 px face letter, 80 px ace) breaks immediately.
- Do not patch the double-drag-listener race with ordering hacks; delete HTML5 DnD.
- Do not move game logic into JS while the Python engine has 156 passing tests; instead
  expose the data the UI needs (move log).
- Do not add a build step or npm dependencies for the app; the visual harness is a
  dev-only tool invoked via `uv run --with playwright`.


## 6. Results (what actually shipped)

Baseline → after, measured by `scripts/visual_check.py` at 1280×720, 1440×900,
1920×1080 and 390×844:

| Check | Before | After |
|---|---|---|
| Page overflow | 1744×1166 at 1440×900 | fits at every viewport |
| Cards clipped/off-screen | 28 of 52 | 0 |
| Adjacent columns overlapping | 7 of 7 pairs | 0 |
| Click selection feedback | 0 highlighted nodes | card + legal piles highlighted |
| Click-to-move | absent | works |
| Mouse drag | silent no-op | lifts a stack, animates, commits |
| `F2` / `F3` | absent | new deal / restart same deal |
| Hint (`H`) | text only | highlights the source card and target pile |
| Reload | loses the game | resumes position and clock |
| Animations | none | FLIP flights from the release point, deal animation, auto-play cascade |
| Test suite | 156 + 112 source-grep | 166 backend + 43 real unit tests + 38 browser checks |

Deviations from the plan, deliberately:

- **`main.py` was not split** into `freecell/engine.py` + `api.py`. It is still
  ~1450 lines, but the split has no user-facing value and would churn the
  imports every test depends on. Left as future work.
- **Golden screenshots** were replaced by geometry and animation assertions
  (`getAnimations().length`, mid-drag layer, reload/resume). Pixel diffs are
  brittle across font stacks; these checks fail for the same reasons a human
  would notice.
- **Animation speed** is on/off (plus `prefers-reduced-motion`), not a slider.
- **Touch** uses the same Pointer Events path as the mouse, so tap-to-select,
  tap-to-move and drag all work, but the suite runs on a desktop Chromium and
  does not emulate touch devices.
- **No axe-core run.** Cards and piles have ARIA labels, the board is
  keyboard-operable and that path is exercised by the browser audit, but a
  formal accessibility scan was not run.
- **No CI job** for the browser audit; `make visual-check` is local-only so CI
  does not need to download Playwright.
- **Portrait phones** get a "rotate for a larger table" hint rather than a
  bespoke portrait layout; eight columns on a 390 px width caps cards at ~40 px.
