# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [2.2.0] - 2026-12-08

### Added

- **A standalone solver prototype** (`solver/`), deliberately *not* wired into the
  API. It carries its own compact state and move generator, best-first / DFS /
  restart search, an exact-state LRU cache, a `{seed, steps}` adapter that
  replay-validates every line through `move_card`, and a reproducible preflight
  runner, so the hint-quality question can be answered with measurements before
  the app depends on the answer. The served hint is still `suggest_move()`.
- `tests/test_solver.py` (engine parity, dead ends, cache, integration),
  `docs/SOLVER-RESEARCH.md` and `docs/SOLVER-PREFLIGHT.md` for the measurements
  and the integration plan, and `scripts/js_solver_probe/` for the browser-side
  probe that was rejected.

### Changed

- **Auto-play is limited to Aces and Twos.** They are never needed as tableau
  landing spots, so exposing one sends it home. The 3..King range now waits for
  a deliberate double-click, drag or Space, even when the old safety rule would
  have sent it automatically. `_is_safe_to_found()` still exists, but only as the
  hint policy.

### Fixed

- **Cards no longer shrink when a column grows.** The card size comes from the
  viewport alone; a longer fan compresses its buried gaps first (top of the
  screen) down to the corner-index floor. Past that floor the table scrolls
  instead of resizing every card on the board.
- **Figure cards no longer draw the grey rounded box** behind J/Q/K. Pip cards
  spread their symbols over the full readable height of the face instead of
  clustering them in a small central square.

## [2.1.0] - 2026-11-29

### Added

- **Optional server-side records** (`FREECELL_DB`, off by default). A finished
  game can be signed with a name: the server re-plays the action list and stores
  it only if the rules call it won, so moves are verified while the clock is
  labelled as the player's report. The browser shows what the house remembers
  about the deal on the table, a win-dialog offer, and two boards (fewest moves,
  most games) plus your own history. One SQLite file, stdlib only, no accounts.
- `records.py`, four `/api/*` records endpoints, a dedicated submission rate
  bucket, and a `Game -> Records...` dialog.
- `tests/test_records.py`, `tests/test_records_api.py`,
  `frontend/js/tests/records.test.js`, eight new browser checks, and a
  container smoke test that writes through the volume and reads it back after a
  restart.

### Changed

- CI runs the Chromium audit in its own `browser` job (pinned Playwright,
  screenshots as an artifact, audit tail in the job summary), so a layout or
  interaction regression fails the build instead of waiting for someone to run
  `make visual-check`. `make test` stays dependency-free.
- `compose.yaml` declares a `freecell-data` volume and passes `FREECELL_DB`
  through; it stays empty unless records are enabled. With records on, the
  deployment is one replica again — documented in `DEPLOYMENT.md`, which also
  gained backup/restore steps.
- The image creates `/data` owned by the runtime user so a named volume
  inherits the right owner on a read-only rootfs.

### Fixed

- Toggling an Options menu item closed the menu: `keepOpen` rebuilt the whole
  menu instead of updating its checkmarks in place.

## [2.0.1] - 2026-11-29

Fixes the upgrade path for a tab that was already open: after 2.0.0 deployed,
every move in a stale page was refused with `422` and reported as an invalid
move, because the browser kept the 1.0.0 JavaScript (the static files were
served with `ETag`/`Last-Modified` and no `Cache-Control`, which is enough for
heuristic caching).

### Fixed

- Every response is sent with `Cache-Control: no-cache`, so the shell and the
  modules are revalidated on each load and answered from the ETag with a 304.
  There is no build step to content-hash the asset URLs, so revalidation is the
  only way an upgrade cannot leave a stale client running.
- A `422` from the API now reads "This page is out of date - reload it to keep
  playing" instead of surfacing as an illegal move. A protocol mismatch is not
  a rules problem and should not send anyone looking for one.

### Added

- `X-App-Version` on every response, so `curl -I` answers "which version is
  actually serving this?".
- `frontend/js/tests/api.test.js`: the payload shapes, the 422 → reload
  mapping, the unreachable-server case.
- Tests pinning `no-cache` on the shell and assets, and the v1 payload
  producing the "unknown request" error.

## [2.0.0] - 2026-11-29

The server stops keeping a game: every request now carries the deal and the
actions played on it, and the engine replays them. This is what makes the app
safe to expose beyond the LAN - two tabs, two players and two replicas are
independent because nothing is shared, not because of a lock.

### Changed - BREAKING

- **The API is stateless.** `{seed, steps}` in, state out. `GET /api/state` is
  gone, `GET` endpoints became `POST` with a reference, and `/api/restore`
  takes an action list instead of a board. Unknown fields are refused (`422`),
  so a v1 client fails loudly instead of silently losing its game.
- `/api/undo` returns the action it dropped (`undone`) and `/api/redo` takes
  that action back; the redo stack lives in the browser, not on the server.
- The live session moved to `sessionStorage` (per tab); settings and statistics
  stay in `localStorage`. Two tabs of one browser are now two different games.
- The container no longer runs "one worker on purpose": workers and replicas
  are interchangeable. `--proxy-headers` is enabled; `FORWARDED_ALLOW_IPS`,
  `FREECELL_TRUST_PROXY` and `FREECELL_RATE_LIMIT` cover the proxy setup.

### Security

- Caps on everything a client controls: 400 actions per request, 60 auto-play
  steps per action, 512 KiB body, 12-ply / 20 000-node search, 240
  requests/minute per client (in-process, no dependency).
- Replay validation: a step list must pass `move_card`, so a forged request
  cannot invent a position - the old `/api/restore` accepted any board.
- Security headers (`CSP` with `frame-ancestors 'none'`, `nosniff`,
  `no-referrer`, `X-Frame-Options`, HSTS on https), `/docs`, `/redoc` and
  `/openapi.json` disabled.

### Fixed

- **The hint no longer suggests moves the engine rejects.** `suggest_move`
  counted the destination column as spare storage when computing how many cards
  a stack move may carry, so up to 20% of suggestions (59 of 300 deals in the
  benchmark) were refused by `move_card`. It now uses the same formula as
  `move_card`, and `scripts/bench_hints.py` reports zero illegal hints.

### Added

- `tests/test_stateless_api.py`: isolation between clients, replay validation,
  every cap, the rate limiter, the proxy-header rule and the security headers.
- `GET /api/health`, a probe that touches no state.
- `scripts/bench_hints.py` and `make bench` (from 1.0.0's follow-up).

## [1.0.0] - 2026-11-29

First tagged release: a complete FreeCell, packaged so a container station can
pull it and serve it without touching Python.

### Added

- **Container image** `ghcr.io/elmuz/freecell` for `linux/amd64` and
  `linux/arm64`: one worker (the engine is a single in-process game), non-root
  UID 10001, read-only root filesystem, `HEALTHCHECK` on `/api/state`.
- **`compose.yaml`** deployable as a Container Station application, with the
  port, image tag and debug tracing as the only knobs.
- **CI** (`.github/workflows/ci.yml`): ruff format/lint, ty, backend tests with
  the 80 % coverage gate, and the frontend unit tests on Python 3.13 and 3.14.
- **Image workflow** (`.github/workflows/image.yml`): builds and smoke-tests on
  every pull request, publishes `edge` from `main` and `1.0.0` / `1.0` /
  `latest` from a `v*` tag.
- `scripts/smoke-container.sh`, shared by `make smoke` and CI, so a green local
  run predicts the image job.
- Documentation: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and
  [docs/API.md](docs/API.md); README rewritten around the container path.

### Changed

- `docs/UX-PLAN.md` now records the frontend decisions that are still binding
  and the open ideas, instead of the completed overhaul checklist.
- Repository history normalised: comments and authorship no longer carry an
  assistant co-author trailer.

### Notes

- The game lives in server memory and the browser keeps position, clock and
  statistics in `localStorage`. A recreate/upgrade loses undo history, not the
  game, as long as the page is reloaded.
- Run exactly one worker and one replica. Two would serve two different games
  from the same URL.
