# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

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
