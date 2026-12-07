# JS solver probe

Status: **research probe, not wired into the app.** It answers one question:
is a pure-JavaScript best-first solver fast enough to run in a Web Worker?

The production UI would put a pure solver under `frontend/js/core/solver/` and a
worker wrapper next to it. This directory is deliberately outside `frontend/`
so it cannot be mistaken for shipped code.

## Run

```bash
# deterministic boards for the Node benchmark (not committed)
uv run python scripts/js_solver_probe/gen_deals.py --seeds 1-100

# 100 deals, 2 s each
node scripts/js_solver_probe/bench.mjs 1-100 2.0 300000

# export one line, then prove it through the Python engine
node scripts/js_solver_probe/export_line.mjs 1 2
uv run python scripts/js_solver_probe/replay_line.py --seed 1 --line scripts/js_solver_probe/line_1.json
```

`bench.mjs` validates every line by applying it to the deal and checking the
win condition; `replay_line.py` is the cross-language authority check. Every
line exported so far replayed through `move_card` and won.

## Measured (Node on the development machine)

| Budget | Solved | Valid lines | Median | p90 |
| --- | --- | --- | --- | --- |
| 0.5 s | 88/100 | 88/88 | 0.05 s | 0.50 s |
| 1.0 s | 95/100 | 95/95 | 0.06 s | 0.57 s |
| 2.0 s | 99/100 | 99/99 | 0.06 s | 0.58 s |
| 5.0 s | 99/100 | 99/99 | 0.06 s | 0.59 s |

These are desktop V8 numbers, not a phone. Mobile will be slower; the shape is
what matters: most deals are fast, the tail is the same hard deals the Python
solver sees, and a 2 s budget is a reasonable first target.

## Caveats

- The JS solver is **advisory**. The Python engine remains the authority; every
  move must still go through `/api/move`, and a "sure to win" line should be
  verified through `move_card` before the UI claims it.
- A client-side `lost` proof is not server-trusted. Do not use it for records.
- This is a second implementation of the rules and search. Keep it aligned with
  Python fixtures and a cross-language replay test, or do not make it
  load-bearing.
- Do not use Pyodide or server-pushed executable code. A static ES module and a
  Web Worker are enough; no build step, no npm dependency.
