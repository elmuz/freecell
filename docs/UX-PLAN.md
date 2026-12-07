# Frontend: decisions, verification, open ideas

This started as the plan for a usability overhaul of an app whose board
rendered 28 of 52 cards off-screen. The overhaul shipped; what follows is the
part that is still true today — the decisions that constrain new frontend work,
what the browser audit proves, and the ideas that are still open.

## Decisions still in force

1. **The engine stays the authority.** Python owns legality, auto-play and
   hints. `core/rules.js` mirrors the rules only to light up targets before the
   round trip; when the two disagree the server wins and the card snaps back.
2. **Plain DOM, no components.** No shadow roots, no custom elements, no
   framework, no build step. Shadow DOM is what forced every event through
   `composedPath()`, wrote drag data twice and made geometry untestable.
3. **Geometry from one function.** `computeLayout()` returns card size, gutters,
   per-column fan offsets and pile positions; `Board.applyLayout()` writes them
   to `--card-w`, `--card-h`, `--strip`. Nothing else sets a pixel size.
4. **Card size is fixed per viewport; the fan gives first.** A fresh column is
   the height budget, so moving cards never resizes the board. A longer column
   tightens its buried gaps first (the cards at the top of the screen), down to
   the `CORNER_INDEX_H` floor (~22 % of the card) so rank and suit stay visible;
   past that floor the table grows taller and scrolls. Only a window resize may
   change the card size.
5. **Pointer Events only.** One code path for mouse, touch and pen. Native
   HTML5 drag-and-drop cannot be scripted, styled or driven on touch; it is
   gone for good.
6. **Motion via FLIP on reused elements.** One element per card id, animated
   from the measured delta. Recreating cards per render loses focus, ARIA and
   the animation origin.
7. **Reduced motion is a first-class path**, not a CSS afterthought:
   `settings.animations` and `prefers-reduced-motion` gate every transition.

## What the browser audit proves

`scripts/visual_check.py` boots the real app in headless Chromium, measures
real geometry and drives real input. 62 checks today: layout at 1280×720,
1440×900, 1920×1080 and 390×844, click-to-move, occupied-target highlight,
double-click, pointer drag (including "the flight starts where you released"),
keyboard shortcuts, hint, reload/resume, mid-flight animations, the optional
records UI (off and on), and zero console errors.

Why it exists: the previous frontend suite grepped source text and passed while
the board was unusable. Anything about layout, drag or animation must be
verifiable in a browser; extend this script rather than adding a source-match
assertion.

What an agent can and cannot do here:

- Can: rasterize and inspect a screenshot, measure overflow/overlap, drive
  clicks and keys, read server state, capture mid-animation frames.
- Cannot: judge taste. Screenshots still need a human.

## Measured result

Baseline (`a2e87ce`) → now, at 1280×720, 1440×900, 1920×1080 and 390×844:

| Check | Before | After |
| --- | --- | --- |
| Page overflow | 1744×1166 at 1440×900 | fits every viewport |
| Cards clipped/off-screen | 28 of 52 | 0 |
| Adjacent columns overlapping | 7 of 7 pairs | 0 |
| Click selection feedback | 0 highlighted nodes | card + every legal landing |
| Click-to-move | absent | works |
| Mouse drag | silent no-op | lifts, animates, commits |
| `F2` / `F3` / `H` | absent | new deal / restart / hint highlighted |
| Reload | loses the game | resumes position and clock |
| Animations | none | FLIP, deal, auto-play cascade |
| Frontend tests | 112 source-grep | 70 real unit tests + 62 browser checks |

## Deliberate deviations

- **`main.py` was not split** into `engine.py` + `api.py`. ~1600 lines is fine
  for one engine with one consumer; the split would churn every test import.
- **No golden screenshots.** Geometry and animation assertions fail for the
  same reasons a human notices, without being brittle across font stacks.
- **Animation speed is on/off**, not a slider.
- **No axe-core run.** Cards and piles have ARIA labels and the board is
  keyboard-operable (exercised by the audit), but no formal a11y scan runs.
- **The browser audit has its own CI job, not a `make test` dependency.**
  `make visual-check` still needs Playwright and Chromium locally; CI installs
  both in a separate `browser` job so the default test target stays fast and
  offline. Screenshots are uploaded as artifacts on failure and on success.

## Open ideas

Ordered by value, with acceptance criteria, so a future session can pick one
up:

1. ~~**Run the browser audit in CI**~~ — **done.** The `browser` job in
   `.github/workflows/ci.yml` installs pinned Playwright + Chromium, runs the
   audit (including the records UI), writes the tail to the job summary and
   uploads `.artifacts/` as `browser-audit`.
2. **Split `main.py`** into `freecell/engine.py`, `freecell/solvability.py`,
   `freecell/api.py`. Done when tests import from modules and the API surface
   is unchanged.
3. **Formal accessibility scan** (axe-core through Playwright) with zero
   serious violations at 1440×900.
4. **Portrait phone layout** instead of the "rotate for a larger table" hint:
   two rows of four columns, cards ≥ 60 px.
5. **Touch-device emulation** in the audit (tap-to-select, tap-to-move, drag)
   instead of desktop-only pointer events.
