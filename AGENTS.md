# AGENTS.md — FreeCell

FreeCell solitaire: a tested Python rules engine (FastAPI) behind a
dependency-free JavaScript table. The core invariant is that **the Python engine
is the only authority on legality**; the browser mirrors the rules solely to
highlight legal drops before a round trip.

## Layout

```
main.py                     Card, GameState, rules, analysis, API, static mount
tests/                      Backend tests (pytest), one file per concern
frontend/index.html         App shell: menu bar, toolbar, board, status bar, dialogs
frontend/css/app.css        All styling; geometry comes from CSS variables
frontend/js/core/           Pure modules (no DOM): rules, cards, layout, store,
                            api, settings — unit-tested with node:test
frontend/js/ui/             DOM layer: board (render/FLIP/drag), chrome (menus,
                            dialogs, status), input (keyboard), sound
frontend/js/app.js          Bootstrap: wires store events to rendering
frontend/js/tests/          Frontend unit tests (node:test)
scripts/visual_check.py     Headless Chromium geometry + interaction audit
scripts/bench_hints.py      Hint-quality benchmark over seeded deals
scripts/smoke-container.sh  Build, run and probe the container image
Dockerfile                  python:3.13-slim + uv, one worker, read-only rootfs
compose.yaml                Deployment for Docker Compose / Container Station
.github/workflows/          ci.yml (checks) and image.yml (build + GHCR publish)
docs/                       ARCHITECTURE.md, API.md, DEPLOYMENT.md, UX-PLAN.md, index.md
```

## Commands

```bash
uv sync --group dev                      # dependencies
make run                                 # dev server on :8000
make test                                # pytest + node:test
make test-backend test-frontend          # individually
make visual-check                        # browser audit, screenshots in .artifacts/
make lint format type-check              # ruff, ruff format, ty
make image smoke                         # docker build + container smoke test
uv run pre-commit run --all-files
```

## Engineering rules

1. **Engine first.** Move validation, auto-play, solvability and hint logic live
   in `main.py`. Add a Python test for every rule change.
2. **The JS rules mirror is for feedback only.** `frontend/js/core/rules.js`
   must agree with `move_card`; when the two disagree the server wins and the
   browser snaps the card back. Keep `frontend/js/tests/rules.test.js` in sync.
3. **No DOM in `core/`.** Those modules are unit-tested in Node with no jsdom.
4. **One geometry source.** Sizes come from `computeLayout()` and are applied as
   `--card-w`, `--card-h`, `--strip`. Never hardcode a card size or stack offset
   in CSS or JS.
5. **Animate with FLIP.** Reuse card elements (keyed by card id) and animate the
   delta; do not recreate cards per render, or animations and focus are lost.
6. **One user action = one undo step.** The API's `collapse_history` groups the
   auto-play cascade with the move that triggered it.
7. **Mutations are serialised** by an `asyncio.Lock`; auto-play and a second tab
   must not interleave.
8. **Persistence is local.** `localStorage` holds settings, statistics and the
   saved session; no user data goes to the server.
9. **Accessibility is not optional.** Every card and pile has an `aria-label`;
   the board is fully keyboard-operable; `prefers-reduced-motion` is respected.
10. **Tests that can see.** Anything about layout, drag or animation must be
    verifiable in a browser. `scripts/visual_check.py` is the gate; extend it
    rather than adding source-grep assertions.
11. **One process, one replica.** `game` is a module-level singleton guarded by
    a per-process lock, so the image runs `--workers 1` and must never be
    scaled out or load balanced. Per-session state would be the prerequisite.
12. **The container is the deployment.** Release images are built and published
    by CI, never by hand; a release is `pyproject.toml` + tag `vX.Y.Z` matching
    it. Pin the Python base by digest in both the Dockerfile and the workflow.

## What not to do

- Do not reintroduce shadow DOM, custom elements or native HTML5 drag-and-drop.
  They caused untestable geometry, duplicated drag data and no touch support.
- Do not hardcode pixel sizes for cards, pips or offsets.
- Do not move game rules into JavaScript and leave the Python engine unused.
- Do not add a build step, npm runtime dependency or framework.
- Do not make the test suite depend on Playwright for the default `make test`;
  the browser audit is an explicit, optional target.
- Do not add a second uvicorn worker, a replica count above 1, or a health
  check that mutates the game (`/api/state` is the probe).
- Do not add a bind mount, a volume or a server-side database: all persistence
  is `localStorage` plus the client's `/api/restore`.
- Do not commit `.artifacts/`.

## Reference

- [README.md](README.md) — user-facing docs and controls
- [docs/index.md](docs/index.md) — documentation index
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — design, data flow, runtime
- [docs/API.md](docs/API.md) — endpoints and the move payload
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — image tags, container stations, upgrades
- [docs/UX-PLAN.md](docs/UX-PLAN.md) — frontend decisions, browser audit, open ideas
- [docs/ROADMAP.md](docs/ROADMAP.md) — solver-backed hints, statefulness, costs and acceptance criteria
