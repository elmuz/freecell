# Roadmap: smarter play, then persistent play

Two research lines, in the order this document recommends. Everything below is
measured or grounded on the current code; each step has acceptance criteria and
a cost estimate so the trade-off is explicit rather than a vibe.

The guiding rule stays the project invariant: **the Python engine is the only
authority**. Anything that decides whether a position is winnable has to live
there, be testable with pytest, and never be mirrored into `frontend/js/core/`.

## 1. What we measured today

`scripts/bench_hints.py` plays seeded deals by following one policy blindly.

| Claim | Measurement (300 deals) |
| --- | --- |
| Following hints never wins | `win=0%`, median **2/52** cards home, best 9/52 |
| Hints are no better than random | random legal moves: `win=0%`, median 2/52, best 10/52 |
| Hints can be **illegal** | 59/300 deals hit a hint the engine itself rejects |
| Hints loop | 192/300 repeat a position before 500 moves; 49 deadlock |

```bash
uv run python scripts/bench_hints.py --seeds 300
```

`has_solvability_path()` is vacuous as a solvability test: it returns `True` at
the first leaf it reaches, so it explores `max_depth + 1` nodes (5–11) and stops
after ~0.3 ms. It proves "one legal N-ply line exists", nothing more — and
`solvability_status()` maps that to `"likely_yes"`.

### The illegal-hint bug, precisely

`suggest_move()` clamps a stack move to `(free + 1) * 2^empty`, counting empty
columns **excluding only the source column**. `move_card()` counts empty columns
**excluding the source *and* the target**. When the target column is empty the
hint asks for up to twice what the engine accepts, and the UI gets a move that
fails validation. One of the two formulas is wrong; the disagreement is the bug.

## 2. Research line A — a solver, not a heuristic

**Benefit.** Hints become trustworthy instead of plausible; "can I still win?"
becomes a real answer; auto-solve works from any position, not just the trivial
endgame; the analysis endpoints stop being decorative. This is the most visible
quality win the project has left.

**Cost.** The search is not the hard part — the existing move machinery already
does **73,000 nodes/s** (budgeted 40-ply DFS with state dedup: 100k nodes in
1.4 s). The hard part is the heuristic that makes the search actually win, the
tri-state answer, and the tests that keep a wrong "unsolvable" from shipping.

### A1. Make hints legal (0.5 day)

Fix the capacity formula so exactly one definition exists, and derive it from
`move_card()`.

- Acceptance: a property test over 500 positions asserts no `suggest_move()`
  result is rejected by `move_card()`; `bench_hints.py` reports 0 `illegal`;
  a unit test pins the formula for the empty-target case.

### A2. A quality harness (done)

`scripts/bench_hints.py` in the repo, baseline recorded above. Every change to
hint or solver logic quotes this number.

### A3. Shallow lookahead hints (2 days)

Score candidate moves instead of taking the first plausible one: 2–3 ply
evaluation, a recent-position ring to forbid cycles, progress terms (foundation
growth, an exposed Ace, a freed column, an empty column created), never undo the
previous move.

- Acceptance: `--seeds 300` gives `win ≥ 50%`, **zero** cycles, **zero**
  illegal, still under 5 ms per deal.
- Honest framing: this is still a heuristic. It stops being *worse than random*;
  it does not become a proof.

### A4. A real solver with a budget (4–6 days)

- **State**: keep `GameState`, add a compact position key (Zobrist) and a
  stack-aware move generator — a run move is one move, which cuts depth and
  branching more than any heuristic.
- **Search**: best-first on a heuristic score with a node/time budget; iterative
  deepening for the cheap path, longer budget for the status query.
- **Hint**: return the first move of the found line; cache the solution per
  position (LRU) so a repeated request is free.
- **Status**: only three answers — `solvable` (line found), `unsolvable`
  (search exhausted inside the cap), `unknown` (cap hit). Never map a heuristic
  to "no"; the current `likely_no` from buried same-suit cards is a false-alarm
  generator.
- **Off the request path**: a worker thread with a hard budget, so a slow search
  cannot block `/api/move`.
- **Fixtures**: deal **11982** is the famous unsolvable Microsoft deal. A solver
  must answer `unsolvable` for it (with a large cap) and `solvable` for 1, 2, 3,
  617, 1941.

Acceptance: ≥ 95 % of 200 seeds solved within 2 s each; `bench_hints.py` with a
solver policy wins 100 % of *solved* deals; a regression test for 11982; p95
`/api/hint` latency < 250 ms (budget), cache hits effectively free.

Risk: a search bug produces a confidently wrong "unsolvable". The tri-state
answer plus the 11982 fixture is the mitigation, not a promise of completeness.

### A5. Precomputed solutions (optional, 1–2 days)

Deals are seeds, so solutions are deterministic. Generate them offline and ship
a compressed table for the classic 32,000 game numbers: instant perfect hints
and "show the solution" with no runtime search.

- Reject: putting a ~30 MB table inside the image by default. Make it an
  optional sidecar/download with a documented policy when a seed is missing.
- Acceptance: a script regenerates the table from a pinned solver revision; a
  replay test proves the shipped line wins every deal in the table.

### A6. "Watch it play" (1 day, after A4)

The solver line already exists; animate it. Not research, just a consumer of
A4.

## 3. Research line B — statefulness

**Observation first:** the blocker is not the database, it is the module-level
`game = GameState()`. And the app is already 90 % stateless — the browser keeps
the position and posts it to `/api/restore`.

Current consequences: one worker, one replica, two tabs share one game, a
container restart drops the live game (the client restores it on reload).

### B1. Make the engine a pure function (2 days)

`POST /api/move {state, move}` returns `{state, moves}`; the position travels in
the request body, no module global, no lock, no shared history.

Benefit: each tab is independent, restarts stop mattering, replicas become free,
and the container is trivially stateless again. Cost: touches every endpoint,
the JS store and the tests — the biggest refactor here, but it *removes*
constraints instead of adding them.

- Acceptance: two tabs play independent games; no module-level mutable state;
  `--workers 4` behaves consistently; request payload < 4 KB; `AGENTS.md`
  rules 7 and 11 rewritten.

### B2. Results store, no accounts (2 days)

Only *finished* games are written, so the DB never holds live state and B2 does
**not** require B1:

```sql
CREATE TABLE games (
  id         INTEGER PRIMARY KEY,
  seed       INTEGER NOT NULL,
  moves_json TEXT    NOT NULL,   -- full move list, for replay validation
  elapsed_ms INTEGER,
  player     TEXT,               -- anonymous nickname, or NULL
  created_at TEXT    NOT NULL
);
```

The server replays `moves_json` from `seed` and records the result only if the
replay actually wins. That makes the leaderboard unspoofable without solving the
deal, and it is the whole reason per-seed leaderboards are attractive here:
deals are reproducible, scores are verifiable.

- Acceptance: a tampered move list is rejected (test); best (time, moves) per
  seed endpoint; the DB lives on a volume; the image still runs with a read-only
  root filesystem; `docs/DEPLOYMENT.md` gains the volume and a backup note.

### B3. Minimal identity (1 day)

Anonymous client id in `localStorage` plus a nickname. No password, no email.

- Acceptance: no PII stored; "delete my games" works from the client id; names
  are length/charset limited and rate limited.
- Cost: naming abuse and impersonation (no auth), which is why it stays opt-in
  and cosmetic.

### B4. Accounts (3–5 days, only if multi-device matters)

Password/OAuth, sessions, reset flows, per-user history, server-side saved games.

- This is where cost outgrows benefit: auth is a security surface, and the
  leaderboard from B2 already works without it. Defer until a second device or a
  social feature is a real requirement.

## 4. Recommended order

```
A1 (bug)  →  A3 (cheap wins)  →  A4 (real solver)  →  B2 (leaderboard)  →  reassess
                                     │
                                     └── A5 / A6 only if the solver lands cleanly

B1 (pure engine) when replicas or multi-tab matter — not before.
B3 / B4 only if the leaderboard is actually used.
```

Why this order: A1 is a bug in a shipped feature; A3 moves the measured number
for two days of work; A4 is the research line with the visible payoff and it does
not touch the API shape. B2 is cheap and independent (finished games only), so it
can land before B1. B1 earns its churn only when scaling or multi-tab becomes a
real requirement.

If only one thing gets done: **A4**. If only one day is available: **A1**.

## 5. What we are not doing

- Not answering "unsolvable" from a heuristic, ever. Only from an exhausted
  search inside a cap, otherwise `unknown`.
- Not proving unsolvability on the request path without a node cap; that is how
  a hint turns into a hung worker.
- Not adopting an external solver binary as the authority: it breaks the "engine
  is the only authority" invariant, adds a C/GPL dependency, and cannot be
  property-tested against `move_card`. Re-evaluate only if A4 stalls.
- Not storing live games server-side: that is the per-session in-memory state
  that B1 removes.
- No leaderboard without replay validation.
- No accounts before results.

## 6. How to check the work

```bash
uv run python scripts/bench_hints.py --seeds 300     # the hint-quality number
uv run python scripts/bench_hints.py --strategy hint --json
make test                                            # pytest + node:test
make visual-check                                    # browser audit, if UI changed
```
