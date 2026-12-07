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
scripts/js_solver_probe/    Pure-JS solver research probe (bench + line replay)
solver/                     Standalone solver package: compact rules, search
                            (best-first/DFS/restarts), exact-state cache,
                            integration adapter, preflight runner (not wired yet)
scripts/smoke-container.sh  Build, run and probe the container image
Dockerfile                  python:3.13-slim + uv, one worker, read-only rootfs
compose.yaml                Deployment for Docker Compose / Container Station
.github/workflows/          ci.yml (checks) and image.yml (build + GHCR publish)
docs/                       ARCHITECTURE.md, API.md, DEPLOYMENT.md, UX-PLAN.md,
                            ROADMAP.md, SOLVER-RESEARCH.md, SOLVER-PREFLIGHT.md,
                            CLIENT-SOLVER.md, LEADERBOARD.md, index.md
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
7. **The server holds no game.** Every request carries `{seed, steps}`; the
   engine replays it (`_replay`) and validates each step through `move_card`.
   No module-level `GameState`, no lock, no session, no `/api/state`. Two tabs
   and two players are independent because of this, not because of discipline.
8. **Persistence is local.** `sessionStorage` holds the live session (deal +
   action list: per tab, survives reload); `localStorage` holds settings and
   statistics (per browser). No user data goes to the server, and there is
   nothing to back up.
9. **Accessibility is not optional.** Every card and pile has an `aria-label`;
   the board is fully keyboard-operable; `prefers-reduced-motion` is respected.
10. **Tests that can see.** Anything about layout, drag or animation must be
    verifiable in a browser. `scripts/visual_check.py` is the gate; extend it
    rather than adding source-grep assertions.
11. **A request has a budget.** Replay cost is bounded by `MAX_ACTIONS`, body
    size, `depth`/`max_nodes` and the per-client rate limit. Never raise those
    caps to make something fit; make the request smaller.
12. **The container is the deployment.** Release images are built and published
    by CI, never by hand; a release is `pyproject.toml` + tag `vX.Y.Z` matching
    it. Pin the Python base by digest in both the Dockerfile and the workflow.
13. **Assume the internet.** The app ships without accounts: TLS and
    authentication belong to the proxy in front, and `X-Forwarded-*` is only
    believed when `FREECELL_TRUST_PROXY` says so.

## What not to do

- Do not reintroduce shadow DOM, custom elements or native HTML5 drag-and-drop.
  They caused untestable geometry, duplicated drag data and no touch support.
- Do not hardcode pixel sizes for cards, pips or offsets.
- Do not move game rules into JavaScript and leave the Python engine unused.
- Do not add a build step, npm runtime dependency or framework.
- Do not make the test suite depend on Playwright for the default `make test`;
  the browser audit is an explicit, optional target.
- Do not reintroduce a server-side game, session dict, cookie-based session or
  endpoint that answers without a `{seed, steps}` reference.
- Do not accept a board from a client, in any shape: replay an action list, so
  that `move_card` is the only thing that can produce a position.
- Do not trust `X-Forwarded-For`/`X-Forwarded-Proto` unconditionally, and do not
  bind-mount a volume: there is no server-side state to keep.
- Do not commit `.artifacts/`.
- Do not wire `solver/` into the API without replay-validating every line
  through `move_card` and keeping the autoplay-cascade parity test green.
- Do not present a solver `unknown` (budget exhausted) as "unsolvable"; only an
  exhausted search may say `lost`.

## Reference

- [README.md](README.md) — user-facing docs and controls
- [docs/index.md](docs/index.md) — documentation index
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — design, data flow, runtime
- [docs/API.md](docs/API.md) — endpoints and the move payload
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — image tags, container stations, upgrades
- [docs/UX-PLAN.md](docs/UX-PLAN.md) — frontend decisions, browser audit, open ideas
- [docs/ROADMAP.md](docs/ROADMAP.md) — solver-backed hints, statefulness, costs and acceptance criteria
- [docs/LEADERBOARD.md](docs/LEADERBOARD.md) — server-side records plan: SQLite, verified
  submissions, identity, phases
