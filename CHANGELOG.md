# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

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
