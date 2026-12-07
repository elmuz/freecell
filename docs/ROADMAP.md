# Roadmap: smarter play, then persistent play

Two research lines, in the order this document recommends. Everything below is
measured or grounded on the current code; each step has acceptance criteria and
a cost estimate so the trade-off is explicit rather than a vibe.

A third line, server-side records (finished games, leaderboards, per-deal
history), has its own plan in [LEADERBOARD.md](LEADERBOARD.md); it is orthogonal
to the two below and does not change the invariant.

The guiding rule stays the project invariant: **the Python engine is the only
authority**. Anything that decides whether a position is winnable has to live
there, be testable with pytest, and never be mirrored into `frontend/js/core/`.

A standalone prototype now lives in `solver/` (compact rules, best-first/DFS/
restarts, exact-state cache, engine-parity tests). It is **not wired into the
API**. Its measurements, two-goal verdict and integration plan are in
[SOLVER-PREFLIGHT.md](SOLVER-PREFLIGHT.md); the app-side route below (A3/A4) is
still how it gets shipped.

The option survey, the measured solver probe and the "loss is monotone"
argument behind the undo boundary are in
[SOLVER-RESEARCH.md](SOLVER-RESEARCH.md). This roadmap remains the plan; that
note is the reasoning and the rejected alternatives.

## 1. What we measured today

Status: **A1 and B1 shipped in 2.0.0.** What follows is the reasoning that led
there, kept because the remaining steps still rest on it.

`scripts/bench_hints.py` plays seeded deals by following one policy blindly.

| Claim | Measurement (300 deals) |
| --- | --- |
| Following hints never wins | `win=0%`, median **2/52** cards home, best 9/52 |
| Hints are no better than random | random legal moves: `win=0%`, median 2/52, best 10/52 |
| Hints could be **illegal** | 59/300 deals hit a hint the engine rejected — fixed in 2.0.0, the benchmark now reports 0 |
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

### A1. Make hints legal (0.5 day) — **done in 2.0.0**

Fix the capacity formula so exactly one definition exists, and derive it from
`move_card()`.

- Acceptance: a property test over 500 positions asserts no `suggest_move()`
  result is rejected by `move_card()`; `bench_hints.py` reports 0 `illegal`;
  a unit test pins the formula for the empty-target case.

### A2. A quality harness (done)

`scripts/bench_hints.py` in the repo, baseline recorded above. Every change to
hint or solver logic quotes this number.

### A3. Shallow lookahead hints (2 days) — **next**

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
- **Fixtures**: do **not** use deal **11982** as an unsolvable fixture.
  `deal(seed)` is Python's `random.Random` shuffle, not Microsoft's FreeCell
  RNG, so seed 11982 is a different layout here (see
  [SOLVER-RESEARCH.md](SOLVER-RESEARCH.md#corrections-to-existing-docs)). Use a
  synthetic position with a known proof, and solver-generated lines verified by
  replay through `move_card`.

Acceptance: ≥ 95 % of 200 seeds solved within 2 s each; `bench_hints.py` with a
solver policy wins 100 % of *solved* deals; a regression test for 11982; p95
`/api/hint` latency < 250 ms (budget), cache hits effectively free.

Risk: a search bug produces a confidently wrong "unsolvable". The tri-state
answer plus the 11982 fixture is the mitigation, not a promise of completeness.

### A5. Precomputed solutions (optional, 1–2 days)

Deals are seeds, so solutions are deterministic. Generate them offline and ship
a compressed table of winning lines: instant perfect hints and "show the
solution" with no runtime search. Two constraints from
[SOLVER-RESEARCH.md](SOLVER-RESEARCH.md#the-state-space-and-what-precomputation-can-and-cannot-do):
one line per deal only helps while the player follows it (otherwise solve the
deviation and cache it), and the classic 32,000 Microsoft deals need
Microsoft's deal algorithm — seed `N` in this app is not Microsoft game `N`.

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

### B1. Make the engine a pure function (2 days) — **done in 2.0.0**

**Priority one** (see §4). The position leaves the server: every mutating call
carries enough to rebuild it, the server replays and returns the result, and no
module global survives.

Send a **move list, not a board**: `{seed, steps: [...]}` → `{state, steps}`.
The engine replays `deal(seed)` and validates every step through `move_card()`,
so the board is never trusted and a crafted payload cannot invent a position
(a rescue from today's `/api/restore`, which accepts any snapshot, including
impossible ones).

Three properties fall out of the same code path, which is why this is the right
shape rather than sending a raw state:

- **Undo/redo** = drop the last user action from the list and replay. The
  snapshot stacks stop being the source of truth for user-level undo
  (`collapse_history` goes away with them), and AGENTS rule 6 — one user action
  = one undo step — becomes the shape of the list. The engine keeps
  `move_card`/`undo` for the search, where it is the only user.
- **Restore** = replay. Same endpoint, no special case.
- **B2 later** = replay the submitted list to validate a leaderboard entry, with
  no extra machinery.

Constraints this design lives or dies on:

1. **The deal must be frozen.** A stored move list is only replayable while
   `deal(seed)` is byte-identical. Pin it with a golden test over a spread of
   seeds before storing anything, or a later `deal()` tweak silently rewrites
the past.
2. **Record the auto-play cascade as steps.** `/api/move` already returns the
   full step list; store *all* of it. If a saved list holds only user moves and
   `partial_resolve()` is later tuned, the replay diverges from what the player
   saw.
3. **The client's save slot is still shared.** `localStorage` is per origin, so
two tabs keep fighting over `freecell.save.v1` even after the server is clean.
   Move the live session to `sessionStorage` (per tab, survives reload) and keep
   settings/statistics in `localStorage`. Without this, "two tabs are
   independent" is only half true.

Cost: touches every endpoint, the JS store and most backend tests — the biggest
refactor here. It *removes* constraints (lock, workers, replicas, restart loss,
lost-response divergence) instead of adding them. Payload grows to seed + a few
hundred steps, ~20 KB worst case, which is nothing on a LAN.

- Acceptance: two tabs on one browser play independent games *including their
  saved sessions*; two browsers never see each other's board; no module-level
  mutable state; `--workers 4` serves consistent behaviour; `kill -9` mid-game
  and reload resumes exactly; a tampered step list is rejected with a test;
  replaying a stored list under a changed auto-play policy yields the same
  board; `AGENTS.md` rules 7 and 11 rewritten.

- Rejected alternative ("session cookie + `dict[session_id, GameState]`", ~1
day): makes the app multi-user this week with almost no client change, but keeps
the singleton's consequences (one worker, restart loss) and is thrown away by
B1. Only worth it if several people must play *before* the refactor lands.

### B2. Results store, no accounts (2 days)

Only *finished* games are written, so the DB never holds live state: B2 does not
*require* B1, but it reuses B1's replay to validate a submission, which is why
they are adjacent in the order.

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

Decision (2026-11-29): **B1 is priority one.** Shipped in 2.0.0, together with
A1 (the illegal hints) and the hardening it needed to be internet-facing. One board for every tab and every
browser is the limitation a second person hits in the first minute; a mediocre
hint only disappoints someone already playing.

```
B1 (pure engine) ✓  →  A1 (hint bug) ✓  →  B2 (results + leaderboard)  →  A3 → A4
```

What 2.0.0 left for this list: `validate_state` became replay validation
(`_replay` in `main.py`), `sessionStorage` carries the tab's session, and the
remaining gap in B2 is that nothing is stored yet - the replay that would make a
leaderboard unspoofable already exists and is tested.

Ride-alongs for B1, because they touch the same call path:

- **A1 first, inside the same branch.** It is an hour, it is a shipped feature
  that hands out illegal moves, and B1 rewrites the endpoint that serves it.
- **`validate_state`/replay hardening** is not a follow-up; it is the point.
- **`sessionStorage` for the live session**, otherwise B1's headline promise is
  false (see B1 constraint 3).

Why B1 before the solver: the engine rewrite is the one change that alters what
the product *is* (one player → several, restart-proof, scalable). Everything in
line A improves a game that one person can already play. A4 is still the largest
quality win and stays second; it will be easier to test behind a server that has
no shared state.

If only one thing gets done: **B1**. If only one day is available: **A1** (the
illegal hints), because B1 does not fit in a day.

Revisit this order if the app is ever exposed beyond the LAN: then per-session
isolation stops being a feature and becomes the security boundary.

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
