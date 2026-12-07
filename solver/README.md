# Standalone FreeCell solver

Status: **prototype, not wired into the API.** The app still serves the old
`suggest_move()` hint. This package is the working solver behind
[`docs/SOLVER-PREFLIGHT.md`](../docs/SOLVER-PREFLIGHT.md).

The engine remains the authority on legality: every line this package returns
is replayed through `main.GameState.move_card` before it is trusted.

## Modules

| File | Responsibility |
| --- | --- |
| `state.py` | Compact state, seeded deal, complete move generator, safe autoplay, forced finish |
| `search.py` | Best-first, exhaustive DFS, randomised restarts, time/node/state budgets, `solved`/`lost`/`unknown` |
| `cache.py` | Exact-state LRU; one solve populates a hint for every prefix of the winning line |
| `integration.py` | `{seed, steps}` adapter; validates the whole remainder through `move_card` |
| `preflight.py` | Reproducible measurement runner |
| `cli.py` | `solve` / `bench` commands |

## Commands

```bash
# one deal
uv run python -m solver solve --seed 1 --time-limit 5 --verbose

# fresh-deal benchmark (the hint-quality number)
uv run python -m solver bench --seeds 1-100 --time-limit 2

# deals + mid-game prefixes + bad positions + undo boundary
uv run python -m solver.preflight --seeds 1-50

# parity, cache, integration, dead-end tests
uv run pytest tests/test_solver.py -q
```

## Reading the answers

* `solved` — a complete winning line is attached. The first move is the hint.
* `lost` — the reachable state space was exhausted. A proof, not a heuristic.
* `unknown` — a budget ran out. Never show this as "unsolvable".

`lost` is monotone along an action list, so the last winnable prefix is a
well-defined undo boundary; see the preflight document for the experiment.
