<p align="center">
  <img src="docs/assets/logo.png" alt="FreeCell logo" width="120">
</p>

<h1 align="center">FreeCell</h1>

<p align="center">
  <em>Windows-style FreeCell in the browser: a tested Python rules engine<br>
  behind a dependency-free JavaScript table.</em>
</p>

<!-- markdownlint-disable MD013 -->
<p align="center">
  <a href="https://github.com/elmuz/freecell/actions/workflows/ci.yml"><img src="https://github.com/elmuz/freecell/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/elmuz/freecell/actions/workflows/image.yml"><img src="https://github.com/elmuz/freecell/actions/workflows/image.yml/badge.svg?branch=main" alt="Container image"></a>
  <a href="https://github.com/astral-sh/uv"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json" alt="uv"></a>
  <a href="https://github.com/astral-sh/ruff"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json" alt="Ruff"></a>
  <a href="https://github.com/astral-sh/ty"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ty/main/assets/badge/v0.json" alt="ty"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT"></a>
</p>
<!-- markdownlint-enable MD013 -->

**The server is the referee.** A Python engine owns the deck and the rules; the
browser mirrors them only to light up legal targets before the round trip. The
API is stateless - every request carries the deal and the moves played on it,
and the engine replays them - so two tabs, two players and a restarted
container never share or lose a board. No framework, no build step, no npm
packages, no external assets.

<p align="center">
  <img src="docs/assets/screenshot.png" alt="A dealt game: click a card and every legal landing lights up" width="760">
</p>

## Features

- **Complete FreeCell rules** — deals, single cards, multi-card stacks,
  foundations, auto-play, win detection, plus solvability analysis and hints.
  Aces and Twos go home automatically; every higher card is your call.
- **A table that fits** — one geometry function sizes the cards for 390 px
  phones, 1280×720 laptops and 4K; card faces are SVG, so they stay crisp.
  Covered cards always expose their rank *and* suit. A growing column tightens
  the buried cards first, then scrolls instead of shrinking the cards.
- **Pointer-event dragging** — mouse, touch and pen; the lifted stack follows
  the pointer, legal piles light up, illegal drops animate back.
- **Three ways to move** — drag, click-to-move (every legal landing is
  highlighted), or double-click to send a card home. Keyboard play is complete.
- **FLIP animation** — cards fly from where you released them, auto-play
  cascades one card at a time, and `prefers-reduced-motion` is respected.
- **Windows-style chrome** — menu bar, toolbar, status bar with game number,
  moves and clock, statistics, select-game dialog, help, synthesized sounds.
- **Reproducible deals** — every deal is a seed, so `Game #42` is always the
  same layout and can be shared or replayed.
- **Nothing to install to play, nothing to back up** — the session lives in
  `sessionStorage` (per tab), stats in `localStorage`; the server keeps no game
  at all, so it restarts, scales and serves several people without noticing.
- **Optional house records** — set `FREECELL_DB` and the server remembers
  finished games: fewest moves, most games, and what the house knows about the
  deal on your table. Opt-in, one SQLite file, still no accounts.

## Quick start

### 1. Run the container (a NAS or a container station counts)

```bash
docker run -d --name freecell -p 8090:8000 --restart unless-stopped \
  --read-only --tmpfs /tmp ghcr.io/elmuz/freecell:latest
```

Or with the bundled compose file, which also works as a QNAP Container Station
application:

```bash
docker compose up -d          # http://localhost:8090
```

`edge` follows `main`, `latest` and `1.0.0` are release tags. Multi-arch:
`linux/amd64` and `linux/arm64`. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

### 2. Run from source

```bash
uv sync --group dev
make run                      # http://localhost:8000
```

### 3. Check it

```bash
make test                     # 188 backend + 55 frontend unit tests
make lint format type-check   # ruff + ty
make visual-check             # headless Chromium geometry/input audit
make smoke                    # build the image and hit its API
```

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
| Records (when enabled) | `Game -> Records…` | — |
| Send to free cell / foundation | right-click | — |

Deals, saves and statistics: the game number in the status bar *is* the seed —
`Game → Select Game…` redeals that layout. The position, elapsed time and your
played/won/streak statistics stay in `localStorage` and survive a reload; the
server never sees them.

## Documentation

| Document | Contents |
| --- | --- |
| [docs/index.md](docs/index.md) | Documentation index |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Container image, tags, container stations, upgrades |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Engine and table layers, state flow, FLIP, drag, geometry |
| [docs/API.md](docs/API.md) | HTTP API and the shape of a move |
| [docs/UX-PLAN.md](docs/UX-PLAN.md) | Frontend decisions, browser verification, open ideas |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Solver-backed hints and statefulness: measurements, costs, acceptance criteria |
| [docs/SOLVER-RESEARCH.md](docs/SOLVER-RESEARCH.md) | Solver options, probe measurements, lost-position/undo argument, ML and precomputation trade-offs |
| [docs/SOLVER-PREFLIGHT.md](docs/SOLVER-PREFLIGHT.md) | Standalone solver prototype: measurements, two-goal verdict, integration plan, remaining routes |
| [docs/CLIENT-SOLVER.md](docs/CLIENT-SOLVER.md) | Browser/Web Worker solver feasibility, trust boundary, progress bar, hybrid vs server-side |
| [docs/LEADERBOARD.md](docs/LEADERBOARD.md) | Server-side records: schema, verified submissions, identity, deployment |
| [AGENTS.md](AGENTS.md) | Conventions for contributors and coding agents |

## Project layout

```text
main.py                    FastAPI app: Card, GameState, rules, API, static files
records.py                 Optional SQLite store for finished games (off by default)
frontend/                  index.html, css/, js/{core,ui}, js/tests/
tests/                     Backend tests (pytest)
scripts/visual_check.py    Headless-Chromium geometry + interaction audit
scripts/bench_hints.py     Hint-quality benchmark (win rate over seeded deals)
scripts/solver_probe.py    Research probe: compact-state best-first solver (not wired into the API)
scripts/js_solver_probe/   Research probe: pure-JS solver benchmark + cross-language line replay
solver/                    Standalone solver package: compact rules, best-first/DFS/restarts,
                           exact-state cache, integration adapter, preflight runner (not wired yet)
scripts/smoke-container.sh Build, run and probe the container image
Dockerfile                 python:3.13-slim + uv, one worker, read-only
compose.yaml               Deployment for Docker Compose / Container Station
docs/                      Architecture, API, deployment, UX notes
```

## License

MIT — see [LICENSE](LICENSE).
