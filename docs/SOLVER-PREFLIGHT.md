# Solver preflight: what works, what to build next

Status: **prototype complete, not wired into the API.** The code lives in
`solver/`; `main.py` and the HTTP surface are unchanged. This note records the
preflight measurements, the design decisions that survived them, and the
development paths that remain. The option survey is in
[SOLVER-RESEARCH.md](SOLVER-RESEARCH.md); the roadmap is in
[ROADMAP.md](ROADMAP.md).

## What was built

A standalone, dependency-free package:

```
solver/state.py       compact state, deal, move generator, safe autoplay,
                      forced finish, engine-parity helpers
solver/search.py      best-first, exhaustive DFS, randomised restarts,
                      budgets, tri-state result (solved/lost/unknown)
solver/cache.py       exact-state LRU cache; one solve populates every prefix
solver/integration.py thin {seed, steps} adapter; validates the whole line
                      through move_card before returning a hint
solver/preflight.py   reproducible measurement runner
solver/cli.py         solve / bench commands
tests/test_solver.py  parity with the engine, dead ends, cache, integration
```

Run it:

```bash
uv run python -m solver solve --seed 1 --time-limit 5 --verbose
uv run python -m solver bench --seeds 1-100 --time-limit 2
uv run python -m solver.preflight --seeds 1-50
uv run pytest tests/test_solver.py -q
```

The package does not import `main.py` at import time. Only
`solver/integration.py` and `solver/verify.py` touch the engine, lazily, to
replay lines. The engine remains the authority on legality.

## Measurements

### Fresh deals

`python -m solver bench --seeds 1-100 --strategy restarts`:

| Budget | Solved | Valid lines | Median | p90 | Unknown |
| --- | --- | --- | --- | --- | --- |
| 0.5 s | 96/100 | 96/96 | 0.070 s | 0.352 s | 2, 35, 59, 79 |
| 2.0 s | 100/100 | 100/100 | 0.073 s | 0.581 s | none |

The 0.5 s row is the interactive-hint regime. The 2 s row is the
deep-but-synchronous regime. A `solved` line is replayed through
`main.GameState.move_card`; 100 % of returned lines won.

The earlier naive probe (no autoplay, no symmetry keys, no restarts) solved
23/30 at 8 s. The three changes that mattered, in order:

1. **Sound autoplay**: collapse the forced Ace/Two foundation cascade.
2. **Canonical visited keys**: free cells and tableau columns are symmetric.
3. **Randomised restarts**: a small noise in the child ordering escapes the
   local traps that trap deterministic best-first.

The restart plan is a fixed list of `(noise, RNG seed)` pairs
(`(0,42), (20,42001), (20,7), (50,13), (20,3), (20,42), (100,7)`), chosen on
the 1–100 hard tail. The first attempt is deterministic and gets half the time
budget (or at most 0.5 s); the rest are short diversified attempts. This is a
measurement-driven heuristic, not a proof of optimality; validate it on a
holdout seed range before calling it stable.

### Holdout validation (seeds 101–300)

The restart plan was tuned on seeds 1–100, so 100/100 there is not evidence by
itself. On the untouched range:

| Budget | Solved | Valid lines | Median | p90 | Unknown |
| --- | --- | --- | --- | --- | --- |
| 0.5 s | 182/200 (91 %) | 182/182 | 0.068 s | 0.462 s | 18 |
| 2.0 s | 197/200 (98.5 %) | 197/197 | 0.062 s | 0.600 s | 105, 208, 251 |

This is the honest generalisation number. The 1.5-point drop is the restart
plan being tuned on 1–100; it is small enough to keep the plan, but the tail is
real. Two of the three 2 s misses are scheduling, not search: deterministic
best-first solves seed 105 in 1.45 s and seed 251 in 1.78 s, but the fast-hint
schedule gives the deterministic attempt only 0.5 s before switching to
restarts. Seed 208 was still `unknown` after 12 s of either strategy and is the
genuine hard tail.

Consequence for the design: **use `restarts` for the fast hint, and
`best_first`/`portfolio` with a longer budget for deep analysis.** Do not reuse
the 0.5 s restart slice for a 10 s proof. A future schedule could keep a short
deterministic probe for the common case and add a long deterministic phase
after the randomized attempts; that is P5 work, not a reason to slow every
hint.

### Mid-game hints

Starting from prefixes of a known winning line (5, 10, 20, 30, 50 moves in),
the solver must find a *new* line from the reached position. On seeds 1–50,
1 s budget:

| Test | Result |
| --- | --- |
| Prefix positions solved | 99/100 |
| Median | 0.072 s |
| Only unknown | seed 2, prefix 5 |

This is the real use case: by the time the player asks for a hint, the deal is
no longer at move zero. The prototype handles it because the search state is a
position, not a deal. The one miss is the same hard deal that needs restarts at
the deal level.

The cache makes the common case free: one successful solve of a line stores the
remaining line at **every** exact position along it. A player who follows the
hint gets a cache hit (no search) at each step until they deviate. The test
`test_cache_serves_every_prefix_of_a_solved_line_for_free` pins this.

### Dead ends: proven, not guessed

The solver has three distinct answers:

* `lost` — the reachable state space was exhausted with no win. A proof.
* `solved` — a replayable winning line exists.
* `unknown` — the node/time/state budget ran out. **Not** a verdict.

On deliberately bad positions (random legal playouts from seeds 1–50):

| Random steps | Fast hint (`lost`/`solved`/`unknown`) | Exhaustive proof (`lost`/`solved`/`unknown`) | Contradictions |
| --- | --- | --- | --- |
| 10 | 13 / 16 / 1 | 13 / 7 / 10 | 0 |
| 25 | 20 / 10 / 0 | 20 / 5 / 5 | 0 |

Many bad positions collapse to a small reachable space: 13 of 50 at ten steps
and 20 of 50 at twenty-five steps are proven lost in milliseconds, often with
zero nodes because they are immediate deadlocks. No case was found where the
fast hint and the exhaustive DFS disagreed on `solved` vs `lost`.

This is the answer to "is this state a dead end?":

* **deadlock** — no legal move; exact, free, instant.
* **lost** — exhaustive proof; often cheap once the position has collapsed,
  expensive or impossible in a resource-rich position; then `unknown`.
* **unknown** — say so and offer a deeper analysis, never a warning.

### The undo boundary

Because loss is monotone along an action list (if `P_{k-1}` is lost, every
descendant is lost; if `P_k` is winnable, every prefix is winnable), the last
winnable position is a well-defined boundary.

Measured on a random 25-move playout from seed 1:

```
prefix 0..23  solved
prefix 24     lost
prefix 25     lost
last_solved=23  first_lost=24  boundary_confirmed=True
```

The final position was proven lost in 0.003 s (50 nodes). The boundary is the
losing move: step 24. This is the exact "undo to a configuration where the game
was still solvable" feature, and it is `O(log n)` solver calls by binary search
when the oracle answers, with escalation for `unknown`.

### Operational numbers

* Peak RSS for a normal 2 s solve: ~49 MB (Python process included).
* A 15 s exhaustive DFS that reached 200 k nodes: ~166 MB.
* A state cap (`max_states`, default 250 k) now bounds memory; exceeding it
  returns `unknown`, never `lost`.
* Lines from best-first/restarts are typically 90–180 moves. DFS can find a win
  with a 5,000-move line on a hard deal; that is a valid proof but a poor hint,
  which is why hints use best-first/restarts and DFS is reserved for proofs.

### Engine parity, not just self-consistency

The compact rules are tested against the engine:

* deals match for seeds 1–100;
* for random positions, the canonical child positions of the solver's move
  generator equal every child `move_card` accepts, up to isomorphism;
* every generated move is accepted by `move_card`;
* the solver's Ace/Two autoplay + forced finish produces exactly the same board
  as `partial_resolve` + `dummy_resolve` on random positions.

That last test is what makes the cache safe to align with the app: the solver's
line prefixes are the positions the app will actually produce after a move.

## Findings against the two goals

### Goal 1 — understand if the current state is a dead end

**Yes, for a useful subset, with an honest fallback.**

* Immediate deadlocks are exact and free.
* Many collapsed positions are proven lost quickly because the reachable state
  space is small; the proof is an exhausted search, not a heuristic.
* Resource-rich positions that are lost may be too expensive to prove; they
  return `unknown`. This is the correct behaviour. The current app's
  `likely_no` buried-card heuristic must not be presented as a verdict.
* The monotone boundary turns a `lost` result into an actionable answer: the
  last winnable step, the losing move, and the winning move at the boundary.

### Goal 2 — a hint that is sure to lead to a win

**Yes, when the status is `solved`, by construction.**

* A `solved` result contains a complete line. The integration adapter replays
  the entire remainder through `move_card` before returning the first move, so
  "sure to win" is not a claim; it is a checked line.
* Fresh deals: 100/100 at 2 s, 96/100 at 0.5 s (seeds 1–100).
* Mid-game: 99/100 at 1 s (seeds 1–50, prefixes of winning lines).
* The cache makes following a hint free; deviation re-solves and can extend the
  cache into a per-deal solution trie.
* When the status is `unknown`, the first move is **not** guaranteed. The UI
  must label it as unproven or fall back to the existing heuristic with a
  different message.

### Are they the same engine?

Yes. `lost` is the exhausted negative result of the same search that produces
`solved`; the hint is the first move of the positive result. The thin layers on
top are:

* a cache, to make repeated hints free;
* a boundary search, to turn `lost` into "undo to step K";
* an optional precomputed line/opening book, to make fresh deals instant.

No second solver is needed for the two goals.

## Development paths

Ordered by value and dependency. The first two are the product; the rest are
performance/quality investments.

### P0 — Prototype hardening (this preflight)

Done: compact rules, parity tests, tri-state search, restart plan, cache,
integration adapter, memory cap, preflight runner. Not done: API wiring, holdout
validation, metrics.

### P1 — Wire the fast hint into `/api/hint` (next)

* Add a process-local `SolutionCache` configured with a ~0.5 s budget.
* Replay `{seed, steps}` through `_replay`; call `hint_for_reference`.
* Return `{move, status: solvable|lost|unknown, remaining_moves, cached}`; keep
  the existing response fields so the current UI keeps working.
* Validate the remaining line through `move_card` before returning (the adapter
  already does this); if validation fails, invalidate the cache entry and
  return `unknown`.
* For `lost`, return `{move: null, status: "lost", deadlock: bool}`; do not
  return the old `suggest_move` as if it were a win.
* Concurrency: the app runs one worker. A 0.5 s CPU-bound search in a sync
  endpoint runs in the threadpool but contends on the GIL. For a single-user
  LAN this is acceptable; for multi-user, put the solver behind a
  `ProcessPoolExecutor` with one or two workers and a semaphore. Do not let a
  deep search block `/api/move`.
* Rate limits already exist; reuse them. A hint is cheap on a cache hit and
  bounded on a miss.

Acceptance: `/api/hint` p95 < 250 ms with a warm cache; every `solvable`
response's move is accepted by `/api/move`; every `solvable` line replays to a
win; `lost` is only returned from an exhausted search; two tabs remain
independent because only the reference is sent.

### P2 — Deep analysis for `unknown` (P1 follow-up)

* `POST /api/analyze` with `{seed, steps, budget_ms}` returns a job id;
  `GET /api/analyze/{id}` polls; the job reports elapsed, nodes, and the best
  foundation count found.
* Run in a process pool with bounded concurrency, a queue, a TTL, and
  cancellation. The job holds a copy of the action list, not a game.
* Do not fake a percentage. Best-first has no "50 % done"; report nodes/time and
  the best line found so far, or use iterative deepening rounds.
* Alternative for a single-user app: a synchronous request with a 5–10 s cap
  behind an explicit "analyze deeper" button. Simpler, but it ties up a worker;
  prefer the process pool.

Acceptance: a deep request never delays a move; cancellation frees the worker;
a job result is replay-validated or `unknown`.

### P3 — Dead-end + undo boundary in the API/UI

* Add an endpoint that returns `{lost, last_winnable_step, losing_move,
  winning_move_at_boundary, proof}`.
* Replay the action list; use the monotone property. Binary search prefixes
  when `solved`/`lost` answers are exact; on `unknown`, escalate the budget or
  fall back to the last proven-solvable prefix. Never treat `unknown` as lost.
* Map the step boundary back to the user-action boundary (auto-play cascades are
  grouped), so "undo to step K" is one Ctrl+Z per user action.
* UI: a non-blocking badge "position proven lost" with an "undo to move K"
  action; no scary language for `unknown`.

Acceptance: the boundary experiment (seed 1, step 24) returns 23/24 in the API;
the UI undoes to the right action; a `lost` result always carries a proof
marker (nodes, solver version, exhausted=true).

### P4 — Precompute popular lines (optional, later)

* The lazy cache already builds a per-deal solution trie as people play.
* For popular seeds, generate a winning line offline and ship a compressed
  table. Measured estimate: ~112 B/deal compressed → ~3.6 MB for 32 k deals,
  ~112 MB for 1 M seeds. Compute is the tail: hours to days of CPU, not a
  request.
* A stored line gives instant hints while the player follows it. On deviation,
  find the first divergence; the prefix before it is winnable by the stored line.
  The solver boundary still identifies the *losing* move; a deviation is not
  automatically a mistake.
* Regenerate with a pinned solver + `deal()` hash; replay every line before
  publishing. The table is derived data, optional, and deletable.
* Do not attempt a full position lookup table; the state space is far too large.

### P5 — Search performance / holdout validation

Current: 100/100 at 2 s, 96/100 at 0.5 s on seeds 1–100. The p90 at 0.5 s is
~0.39 s, so a 250 ms p95 target needs either a smaller budget with more
`unknown`, a faster core, or a better search.

Routes to investigate, in order:

1. **Holdout validation** (done): seeds 101–300 give 197/200 at 2 s and
   182/200 at 0.5 s. The plan is slightly tuned on 1–100 but still generalises.
   The next iteration is a schedule that keeps the fast deterministic probe but
   adds a long deterministic phase after the randomized attempts, or derives
   restarts from a position hash instead of a fixed list.
2. **Heuristic variants**: the current score is foundation progress, empty
   columns/free cells, exposed low cards, runs, buried cards. Test
   mobility-aware terms and a 1-ply lookahead on the child ordering.
3. **Beam/limited-discrepancy search**: keep the best W nodes at each depth for
   hints. It is not a proof strategy, but it may cut the tail. Keep DFS for
   `lost`.
4. **C/Rust core** if pure Python cannot hit the target. The compact state is
   simple and already isolated; a small extension or a standalone binary with a
   JSON protocol is feasible. It must still return moves validated by the
   engine. This is a bigger dependency decision; do not start it before the
   holdout numbers show the need.
5. **Parallel restarts** for deep analysis only: multiple processes with
   different restart seeds, first win cancels the rest. Not for the fast hint.
6. **Client-side Web Worker**: measured viable (99/100 on seeds 1–100 at 2 s in
   desktop V8); see [CLIENT-SOLVER.md](CLIENT-SOLVER.md). The recommended shape
   is a hybrid—client fast hint with a budget bar, server deep/proof fallback—
   not a full second engine in the browser.

### P6 — ML move ordering (after a stable baseline)

A learned policy/value model can rank moves or triage positions for deep
analysis, but it cannot certify `lost`. The solver is the label source, so this
comes after P1–P5. Start with imitation of the solver's first move or
"solvable within N nodes"; split by deal; measure node reduction at fixed win
rate and calibration, not accuracy. Prefer using the model offline to improve
precomputed lines over adding PyTorch to the runtime. Details in
[SOLVER-RESEARCH.md](SOLVER-RESEARCH.md#option-c--machine-learning-a-good-learning-project-not-the-first-step).

### P7 — Production hardening

* Cache versioning: a process restart clears the in-memory cache. If it is ever
  persisted, key it by `deal()` hash + move-generator/solver version; a stale
  line must never be served after a rules change.
* Metrics: status counts, p50/p95/p99, cache hit rate, `unknown` rate, nodes per
  request, memory. These decide whether P5 is needed.
* A `lost` result must be reproducible: store the solver version and the
  exhausted flag in the response/log.
* Multi-worker: each process has its own cache; correctness is unaffected, but
  work is duplicated. A shared cache is optional and must remain derived data.
* The in-memory cache is not thread-safe. Keep one cache per worker process, or
  guard it with a lock; do not share it across FastAPI threadpool calls without
  synchronization.
* Keep the stateless invariant: no board is accepted, no game is stored, the
  solver cache is disposable.

## Risks and mitigations

| Risk | Why it matters | Mitigation |
| --- | --- | --- |
| False `lost` from an incomplete move generator | Worst possible UX: telling a winning game it is lost | Parity test against `move_card` on random positions; only exhausted results; cross-check hint vs DFS; replay every line |
| Timing variability | A 2 s budget can miss a line under load | Node budget + time budget; `unknown` is honest; restart plan; deep analysis fallback |
| Memory blow-up | Exhaustive DFS can grow | `max_states` cap; process pool isolation; metrics |
| Cache misalignment with app autoplay | A cached prefix would not match the app's board | Exact-state keys; cascade parity test; replay validation; invalidate on failure |
| Stale cache after upgrade | A line can become illegal after a rules change | Process restart for now; version key if persisted |
| Long DFS lines | A 5,000-move "win" is not a usable hint | Hints use best-first/restarts; DFS only for proofs; if a line is too long, show the first move and a warning |
| Overfit restart plan | 100/100 on 1–100 is not a universal result | Holdout 101–300; re-tune; report the tail |
| CPU-bound search blocks requests | One slow hint delays a move | Cache; 0.5 s cap; process pool/semaphore for deep work |

## Recommended next slice

Do **P1** first: wire the fast hint with the cache and replay validation. It is
the smallest change that makes both goals visible, and it produces the metrics
(status mix, p95, cache hit rate) needed to decide P2–P5.

Then **P3**: the undo boundary is the feature that turns "lost" into something
the player can act on, and the monotone experiment already proves the shape.

Do not start with ML or a full precompute table. Both are more expensive than
the remaining classical work, and the solver is already a label source for the
former and a lazy-cache substitute for the latter.

## Reproduce

```bash
# full engine + solver test suite
uv run pytest tests/ -q

# fresh deals: the number that matters for hints
uv run python -m solver bench --seeds 1-100 --time-limit 2
uv run python -m solver bench --seeds 1-100 --time-limit 0.5

# the consolidated preflight (deals, mid-game, bad positions, boundary)
uv run python -m solver.preflight --seeds 1-50

# one hard deal, with the restart plan and a longer budget
uv run python -m solver solve --seed 2 --time-limit 5
```
