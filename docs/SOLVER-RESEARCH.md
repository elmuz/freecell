# Solver research: lost positions, winning hints, and what to build

Status: research note. No engine change, no new API. It records what was
measured, what is feasible, what is not, and the order this document
recommends. The implementation plan stays in [ROADMAP.md](ROADMAP.md); this note
is the reasoning behind it. A standalone prototype now exists in `solver/`;
its measurements and integration plan are in
[SOLVER-PREFLIGHT.md](SOLVER-PREFLIGHT.md).

## The question, split into three

The request "help me know when the game is lost and give me a winning hint"
contains three different questions with very different costs:

| Question | Answer | Cost | Honest label |
| --- | --- | --- | --- |
| Is the **deal** winnable? | almost always yes | irrelevant at play time | `deal_solvable` |
| Is **this position** still winnable? | yes / no / unknown | expensive; a proof needs exhaustive search | `solvable` / `lost` / `unknown` |
| What is a **winning next move**? | one move, plus the line behind it | as expensive as the position question | `hint` |

Conflating them is what makes the feature look impossible. The deal question is
almost never the interesting one; the position question is the one the player
actually asks. And the third question is not a separate search: once a winning
line exists, its first move **is** the hint.

A fourth, useful distinction:

- **deadlock** — no legal move exists. Cheap, exact, already detected.
- **lost** — legal moves exist, but no continuation reaches a win. Expensive;
  only a search that exhausts the reachable state space proves it.
- **unknown** — the budget ran out. This is not "lost" and must never be shown
  as one.

## What the current code actually does

- `suggest_move()` is a priority list, not a search: safe foundation move, then
  a stack move that shortens/empties a column, then parking a card that covers
  an Ace, then any legal move. It has no lookahead and no cycle memory.
- `has_solvability_path()` returns `True` at the first leaf of a depth-limited
  DFS. It proves "one legal N-ply line exists", not "the position is winnable".
- `solvability_status()` maps that to `likely_yes` / `likely_no`, and its
  `likely_no` is a buried-suit heuristic. It is a warning heuristic, not a
  verdict.
- `_get_legal_moves()` deliberately omits stack moves, so it is not a complete
  move generator for a solver.

Reproduced with the current code:

```text
uv run python scripts/bench_hints.py --seeds 100
hint    deals=100  win=0%  {'cycle': 79, 'deadlock': 21}
        cards home: median 2/52 best 8/52   moves median 12   2.13 ms/deal
random  deals=100  win=0%  {'cycle': 71, 'deadlock': 29}
        cards home: median 1/52 best 8/52   moves median 12   0.73 ms/deal
```

The 300-deal baseline in the roadmap is the same story (`win=0%`, median 2/52,
192/300 cycles). The Hint button is not merely suboptimal; it is not a hint
toward a win.

## The useful structural fact: loss is monotone

This is the single most important observation for the product, and it is not in
the roadmap yet.

Let `P_0` be the deal and `P_k` the position after `k` legal steps. If `P_k` is
winnable, then `P_{k-1}` is winnable: play the move `P_{k-1} -> P_k`, then the
winning continuation. Contrapositive: **if `P_{k-1}` is lost, every descendant
`P_k` is lost.** "Lost" is a property of the position, not of the history that
reached it.

Consequences:

1. **Solvability along one action list is a prefix.** There is a boundary `K`
   such that `P_0 … P_K` are winnable and `P_{K+1} …` are lost. One solve at the
   current position plus a binary search over the action list finds `K` in
   `O(log n)` solves, not `O(n)`.
2. **The losing move has a precise name.** If `P_{K}` is winnable and `P_{K+1}`
   is lost, the step `K+1` is the move that lost the game. The UI can say
   "move 37 lost the game; undo to move 36" and show the winning move at `P_K`.
   That is exactly the "undo to a configuration where it was still solvable"
   feature, with a proof instead of a guess.
3. **A lost result is cacheable downward.** Once a position is proven lost, its
   descendants are lost; once a position is proven winnable with a line, its
   prefixes are winnable. A position cache is therefore a set of proven facts,
   not a guess.
4. **The initial deal is the safety net.** Published analyses find unsolvable
   deals only in the tens of thousands (the classic 32,000 contain one, game
   11982). For a normal deal, `P_0` is winnable, so the boundary `K` exists. If
   the deal itself is lost, the answer is immediate and rare.

Caveats, because they matter for correctness:

- Monotonicity holds for **exact** answers. `unknown` is not `lost`; a binary
  search must escalate the budget or fall back to the precomputed line, never
  treat `unknown` as a direction.
- The boundary is at the step level. Auto-play cascades are grouped into one
  user action, so map the step boundary back to the user action before showing
  "undo".
- This assumes the engine's move set is complete and the solver does not miss a
  legal move. A solver that omits stack moves or mishandles the foundation can
  "prove" a false loss. The move generator must be property-tested against
  `move_card`; a false `lost` is the one bug this feature cannot afford.

The monotonicity does **not** mean every earlier position is a good position.
It only says it is winnable. The hint at `P_K` is the first move of a winning
line, which is what the player asked for.

## Why a "this deal is unwinnable" flag is the wrong default

Almost every FreeCell deal is winnable. The classic 32,000 have one unsolvable
deal; random deals are in the same regime (`>99.9%` winnable in published
analyses). A flag that fires on the deal will be wrong or useless almost every
time, and a heuristic `likely_no` will cry wolf on normal, recoverable
positions. The current `_find_buried_cards()` already does this: it treats a
buried same-suit card as evidence, but buried cards are normal and often
recoverable.

The useful flag is position-level and proof-based:

- `deadlock`: no legal move. Exact, free, show it immediately.
- `lost`: only after the search exhausts the reachable state space. Show the
  search cost and offer the undo boundary.
- `unknown`: the budget ran out. Say so. Offer a deeper analysis, do not warn.

## The state space and what precomputation can and cannot do

The full position space is astronomically large. A lookup table of "position →
win/loss" is not feasible, and neither is "precompute all branches": the root
branching factor is about 10.7 legal moves (measured over 500 deals: mean 10.7,
median 11, range 8–15), so ten plies is already `~10^10` lines. The branching
factor drops as cards reach the foundations, but the tree is still exponential.

What **is** tractable:

| Artifact | Coverage | Measured / estimated size | Compute | Useful after deviation? |
| --- | --- | --- | --- | --- |
| One winning line per deal | exact seed | ~216 B/deal raw, ~112 B/deal zlib (23-line sample) | one solve per deal | no; needs re-solve |
| Opening book (first K moves) | first K moves | ~2 B/move/deal | one solve per deal | no |
| Solution trie (positions actually visited) | grows with play | one line per cached position | one solve per new position | yes, if the position was cached |
| Full position table | all positions | impossible | impossible | — |
| Endgame tablebase | very few cards left | huge; not practical in general | huge | — |

Storage extrapolation from the probe's compressed lines:

- 32,000 deals: ~3.6 MB compressed.
- 1,000,000 deals (the app's seed space): ~112 MB compressed, ~216 MB raw.

Compute is the harder half. The probe's median solve is 0.14 s, but 7 of 30
deals hit the 8 s cap; the tail dominates. A production solver with better move
ordering, a transposition table and a stronger heuristic should cut both the
median and the tail, but a one-off generation run is hours to days of CPU, not
seconds. That is acceptable for an optional offline artifact, not for a request.

The practical design is therefore **lazy, not exhaustive**:

1. Solve on demand, cache the line keyed by a canonical position.
2. Serve hints along the cached line for free.
3. On deviation, solve the new position and cache that line too. The cache
   becomes a partial solution trie for the paths this player actually took.
4. Optionally ship a precomputed table for a curated set (the app's popular
   seeds, or a classic set) so the first hint of a fresh deal is instant.

A cached line is derived data, not a game. It must be replayed through
`move_card` before being served, and it must be invalidated when `deal()`, the
move generator or the solver changes. Version the cache with a rules/solver
hash, or a stale line can silently become illegal after an upgrade.

## Option A — a real solver (recommended first)

This is the foundation for everything else. The roadmap's A4 is the right
shape; this note only sharpens it.

What the solver needs:

- **Compact state**: `tableau` (8 tuples), `free_cells` (4), `foundations`
  (4 counts per suit). No `GameState` clone per node, no snapshot history.
- **Complete move generator**: single cards, stack moves as one macro move (the
  engine already validates them), foundation moves, free-cell moves. The
  current `_get_legal_moves()` is not complete.
- **Symmetry reduction**: free cells are interchangeable; empty columns are
  interchangeable; moving a whole column onto an empty column is pointless.
  The probe uses these three and keeps the branching factor honest.
- **Move ordering / heuristic**: foundation progress, empty columns, free
  cells, long runs, buried cards. Safe foundation moves first, free-cell
  parking last.
- **Transposition table** keyed by a Zobrist/compact position hash, with the
  search budget. The probe's `seen` set is the cheap version.
- **Budget and tri-state**: node/time cap; only `solvable` (with a replayable
  line) and `lost` (only after exhaustion) are proofs; everything else is
  `unknown`.
- **Off the request path**: the deep search runs in a worker process/thread with
  a hard cap; the hint endpoint uses a small synchronous budget and the cache.

Measured with the research probe (`scripts/solver_probe.py`), a naive greedy
best-first search, 8 s / 250k nodes per deal:

| Metric | Value |
| --- | --- |
| Deals solved within 8 s | 23 / 30 (77 %) |
| Valid lines (replayed through `move_card`) | 23 / 23 |
| Median solve time | 0.14 s |
| Median nodes to solve | 951 |
| Solution length | 92–125 moves |
| Timeouts | seeds 2, 14, 17, 19, 22, 24, 28 |
| Harder seeds at 30 s | seed 17 solved at 10.7 s; 2 and 14 still timed out |

This is a **solver recall** number, not a deal-solvability number: the timeouts
are not evidence that those deals are unsolvable. It does show the shape of the
work: a simple search already finds valid 100-move lines in under a second for
most deals, and the hard tail is where the engineering goes.

Acceptance criteria (same spirit as A4, made testable):

- ≥ 95 % of 200 seeded deals solved within 2 s each, and the 5 % tail is
  `unknown`, never `lost`.
- Every `solvable` answer carries a line that replays to a win through
  `move_card`; every `lost` answer carries an exhaustive-search marker (nodes,
  version) and no line.
- The move generator is property-tested against `move_card`: every generated
  move is accepted, and randomized play cannot find an accepted move the
  generator missed.
- p95 `/api/hint` < 250 ms with a warm cache; cache hits effectively free.
- A synthetic lost position (small reachable state) is answered `lost`; a
  synthetic won position is answered `solvable`; neither is answered from a
  heuristic.

## Option B — precomputed lines and deviation detection

This is the best UX per unit of runtime work, and it composes with A.

With a stored winning line for a deal:

- If the player's action list matches the line's prefix, the hint is the next
  move of the line. Instant, guaranteed winning.
- If the player deviated, find the first divergence. The position before it is
  winnable (the stored line proves it), so the UI can say "undo to here and play
  this line" without any search.
- The first divergence is **not** necessarily the losing move; the player may
  have found another winning line. Only the solver boundary from the
  monotonicity argument names the losing move. Do not label a deviation as a
  mistake unless the solver proves the resulting position lost.

This gives two distinct, honest messages:

- "You can still win; here is the stored line from here." (deviation, still
  winnable)
- "This position is lost; the last winnable position was after move 36." (solver
  proof)

For uncovered seeds, solve on demand and cache the line; the same logic applies
after the first solve. A per-deal solution trie is the natural data structure:
each solve adds a path, and repeated play reuses it.

Sizing and operations:

- One line is ~200 B; an LRU of 10k positions is ~2 MB; a persistent SQLite of
  1M positions is ~200 MB, which is why the default should be "generate on
  demand + optional offline table", not "ship everything in the image".
- A regeneration script must be pinned to a solver revision and a `deal()` hash,
  and must replay every line before publishing it.
- The table is optional and derived; deleting it costs only recomputation. It
  does not change the stateless server invariant.

## Option C — machine learning (a good learning project, not the first step)

What a model can do here:

- **Policy prior**: rank legal moves by the probability that they are on a
  winning line. This is the most direct win: it cuts the branching factor and
  the node count.
- **Value heuristic**: estimate `P(win | position)` or the expected remaining
  moves; use it to order best-first nodes or to triage which positions deserve
  a deep proof.
- **Triage**: if the value is very low, launch the expensive solver; if high,
  answer with a cheap hint. The model is a router, not a judge.

What it cannot do:

- **Certify `lost`.** A probability is not a proof. A false "unsolvable" is the
  one UX bug this feature cannot afford. Only an exhausted search (or a
  precomputed proof) may say `lost`.
- **Replace the solver's move generator or legality checks.** The engine stays
  the authority.

Data is the bottleneck. Solver labels are expensive, and the model needs
positions, not just deals:

1. Generate positions by random and heuristic playouts from many deals.
2. Label them with the solver: winnable/lost, distance to win, the solver's
   first move.
3. Split by **deal**, not by position: positions from the same deal leak
   information and inflate accuracy.
4. Sample near the decision boundary (positions where the solver struggles) for
   the most useful labels.

Model choices, from cheapest to most ambitious:

- A small MLP on a fixed feature vector (foundation counts, free cells, column
  heights, run lengths, buried cards, card bitmaps). Easy to train, easy to
  export, fast enough for request-time ordering.
- A CNN/transformer over the 8 tableau sequences and 4 foundations. Better
  representation, more data and compute.
- AlphaZero-style policy/value + MCTS. Attractive as a research project, but
  much more compute than the problem needs; FreeCell is deterministic and
  single-player, so best-first search is the natural fit.

Evaluation must be solver-centric, not accuracy-centric:

- At a fixed node/time budget, does the win rate go up? Does the median nodes
  to solve go down (target: 2× fewer at the same win rate)?
- Is the value calibrated (Brier score / expected calibration error)? A model
  that says 99 % when the truth is 90 % is worse than no model for UX.
- Top-1/top-3 agreement with the solver's first move.
- Hold out whole seeds; report the tail, not only the mean.

Deployment is a real cost in this repo. The app has zero heavy runtime
dependencies and no build step; adding PyTorch to the image is hundreds of MB,
a new CI surface and a new supply-chain risk. Better options, in order:

1. **Train offline, use ML only to improve the precomputed lines/opening book.**
   Ship the lines, not the model. Zero runtime dependency; the benefit is baked
   into the artifact.
2. **Export a small model** (a few hundred KB of weights) and run it in pure
   Python/NumPy, or ONNX if the dependency is acceptable. Only if request-time
   ordering proves necessary.
3. A separate research environment (`research/` with its own dependency group)
   that never enters the production image.

Effort: a data pipeline, a training loop, an evaluation harness and an
integration path is weeks, not days, and it is a separate branch. The payoff is
uncertain until the classical solver has a baseline. The right first ML
exercise is **imitation of the solver's first move** or **prediction of
"solvable within N nodes"**, not AlphaZero from scratch: it is measurable,
small, and teaches the data/labeling/calibration loop without risking the
product.

## Option D — asynchronous deep analysis ("let the user wait")

Reasonable, but not for the Hint button.

- Hints should be synchronous and fast: a small budget, a warm cache, and a
  shallow fallback. If the solver has no answer, return `unknown` with a
  plausible move and an "analyze deeper" action.
- Deep analysis is an explicit user action. `POST /api/analyze` with
  `{seed, steps, budget}` returns a job id; the UI polls or uses SSE; the job
  reports nodes, elapsed time and the best foundation count found; the user can
  cancel. The job holds a copy of the action list, not a game; the result is
  advisory and replayable.
- Run it in a `ProcessPoolExecutor` (CPU-bound Python, GIL), with bounded
  concurrency, a queue, a TTL and the existing rate limits. A long search must
  not block `/api/move`.
- Progress is not a percentage. Best-first has no meaningful "50 % done"; report
  nodes/time and the best line found so far, or use iterative deepening rounds
  that report a best line each round.
- Multi-replica deployments need sticky routing or a shared job store. The
  current single-container deployment does not, so defer that complexity.

## Recommended order

```text
A3 (honest shallow hints)  ->  A4 (real solver + tri-state)  ->  B (precomputed lines + undo boundary)
                                                   \->  D (async deep analysis, only if needed)
                                                   \->  C (ML move ordering, separate research branch)
```

1. **A3 first** (days): cycle memory, 2–3 ply scoring, move ordering, no illegal
   moves. It stops the Hint button from being worse than random and gives a
   baseline for everything else. It is not a solvability oracle.
2. **A4 next** (the main investment): compact state, complete macro-move
   generator, transposition table, budget, tri-state, cache, worker. This is
   what makes "lost" and "winning hint" real.
3. **B after A4**: precompute lines for a curated set, add deviation detection
   and the monotone undo boundary. This is the feature the player sees: "you
   are lost; undo to move 36" and "here is the winning move".
4. **D only if the UX needs it**: an explicit deep-analysis job for positions
   the fast solver leaves `unknown`.
5. **C as a separate research branch**: after A4 provides labels and a
   baseline. Start with move ordering, measure node reduction, keep the proof
   authority in the search.

If only one thing is built: **A4**. If only one thing is built this week: A3,
because it removes the cycles and the illegal-looking hints without pretending
to solve the game.

## Corrections to existing docs

- **Game 11982 is not a valid fixture.** `deal(seed)` uses Python's
  `random.Random(seed).shuffle`, not Microsoft's FreeCell RNG. Seed 11982 in
  this app is a different layout from the famous unsolvable Microsoft deal. The
  "Windows-style Game #" wording is only a numeric label; it does not promise
  layout compatibility. A4's regression fixture must be a synthetic position
  with a known proof (or a solver-generated fixture verified by replay), not
  seed 11982. If Microsoft compatibility is wanted, implement the Microsoft
  deal algorithm explicitly and test against known layouts first.
- **`has_solvability_path` is not a solvability test.** The roadmap already
  says this; keep it out of the status endpoint's `likely_yes` path or rename
  the output so no client can read it as a verdict.
- **`_get_legal_moves()` is not a complete move generator** (no stack moves).
  A solver must not reuse it as-is.

## What was tried and rejected

- **Full position lookup table.** The state space is too large; no storage
  budget makes it tractable.
- **Precompute all branches.** Exponential in depth (~10.7 branching at the
  root); not feasible.
- **Heuristic `likely_no` as a warning.** False alarms on recoverable
  positions; it is the current bug, not a solution.
- **Letting a model declare `lost`.** A probability is not a proof; rejected.
- **Client-side solver.** Duplicates the rules authority, costs battery, and
  cannot be trusted by the server; rejected.
- **External solver binary as the authority.** Breaks the engine invariant and
  cannot be property-tested against `move_card`; already rejected in the
  roadmap.
- **AlphaZero from scratch as the first ML step.** Too much compute for an
  unproven gain; start with supervised move ordering.

## Open questions / next experiments

1. How much does a transposition table + move ordering improve the probe's 77 %
   at 8 s? Target: ≥95 % at 2 s before calling A4 done.
2. What is the reachable-state size of a genuinely lost mid-game position? If
   it is small, `lost` proofs are cheap in the cases that matter; instrument
   an exhaustive search on synthetic lost positions.
3. Does the monotone binary search find the undo boundary in `O(log n)` solver
   calls in practice, given `unknown` at some midpoints? Measure on real action
   lists.
4. What is the compressed size of a 32k-line table produced by the production
   solver (not the 23-line probe sample)? Confirm the ~3.6 MB estimate.
5. Does a learned policy reduce nodes by ≥2× at the same win rate on held-out
   seeds? If not, keep the hand heuristic and stop.
6. Can the app's `deal()` be frozen with a golden test before any line cache is
   persisted? Yes, and it must be; see the B1 constraint in the roadmap.

## Reproduce

```bash
# current hint quality
uv run python scripts/bench_hints.py --seeds 100

# solver research probe (not the production solver; validates every line)
uv run python scripts/solver_probe.py --seeds 1-30 --time-limit 8
uv run python scripts/solver_probe.py --seeds 1-10 --json

# the full test suite after any engine change
make test
```
