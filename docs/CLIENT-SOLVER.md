# Client-side solver: feasibility, trust boundary, and the progress bar

Status: **feasibility probe measured, not wired into the UI.** The probe lives
in [`scripts/js_solver_probe/`](../scripts/js_solver_probe/). This note answers
the question “should the browser compute the search instead of the server?”
and records the measured case for and against.

## Short answer

**Technically yes.** A pure-JavaScript best-first solver in a Web Worker is fast
enough for a 2–5 s hint on desktop V8:

| Budget | Solved on seeds 1–100 | Valid lines | Median | p90 |
| --- | --- | --- | --- | --- |
| 0.5 s | 88/100 | 88/88 | 0.05 s | 0.50 s |
| 1.0 s | 95/100 | 95/95 | 0.06 s | 0.57 s |
| 2.0 s | 99/100 | 99/99 | 0.06 s | 0.58 s |
| 5.0 s | 99/100 | 99/99 | 0.06 s | 0.59 s |

Every exported JS line replayed through the Python `main.GameState.move_card`
and won. The probe is a real search, not a mock: compact state, safe autoplay,
canonical visited keys, best-first, randomised restarts.

**But I would not move the whole brain to the client first.** The measured
speed is good; the cost is a second implementation of the rules and the search,
plus a trust boundary where the client can only *propose* and the server must
still validate. The recommended first step is a **hybrid**: client-side fast
hint with a progress bar, server-side deep/proof fallback. Move the whole solver
to the client only if server CPU or offline use becomes the binding constraint.

## What the probe proves

- Pure JS, no build step, no npm dependency, no Pyodide, no WebAssembly.
- The client already has the current board, so the worker does not need the
  deal RNG or any server round trip to start searching.
- The existing `frontend/js/core/rules.js` already mirrors legality; a complete
  move generator is an extension of that module, not a new framework.
- Desktop Node is a proxy for the browser (both V8). It is not a phone; see the
  mobile caveat below.
- The hard tail is the same as the Python solver’s: one or two deals per hundred
  need a different restart or a longer budget. The JS plan is tunable; adding
  one restart pair moved the first 30 deals to 30/30 at 2 s.

## The three architectures

| | Server async job | Client Web Worker | Hybrid |
| --- | --- | --- | --- |
| One rules/search implementation | **yes** (Python) | no (Python + JS) | no (Python + JS) |
| Server CPU per hint | yes | **near zero** | low |
| Works on slow phones | **yes** | slower, battery cost | **yes** (falls back) |
| Progress bar | job polling / SSE | **natural, local** | natural |
| Offline after load | no | **yes** | partial |
| `lost` proof trusted by server | **yes** | no, unless re-searched | server confirms |
| Records/leaderboard verification | **yes** | server replay only | server confirms |
| Maintenance cost | low | **highest** | medium |
| Risk of rule divergence | none | **highest** | medium |

### Server async job

The Python solver already exists and is tested. Add `POST /api/analyze` and a
job record (or a synchronous 5–10 s request behind an explicit button), poll for
progress, and show the same progress bar. This gives the exact UX the user
asked for without duplicating anything, and it keeps `lost` and “sure to win”
server-authoritative. The cost is CPU per active hint and a worker pool/queue
for concurrency.

This is the **lower-risk first step**.

### Client Web Worker

The worker computes locally; the main thread stays responsive; progress is a
`postMessage` away. It scales with the number of clients, works offline after
the app loads, and has no queue. The costs:

- **Second implementation.** `rules.js` and the solver must match
  `move_card` and the autoplay cascade. That is a permanent parity obligation.
- **Untrusted proof.** A client `lost` is not a server proof. A winning line can
  be verified by replaying it through `move_card` (cheap), but an unsolvable
  claim cannot be verified without doing the search again.
- **Device variance.** Desktop V8 solved 99/100 at 2 s; a mid-range phone may be
  2–5× slower. Budget caps, cancellation and a server fallback are mandatory.
- **Throttling.** Background tabs throttle workers; a user who switches away
  may come back to a stalled search. Use `visibilitychange` to pause/abort and
  tell the user.
- **Battery/thermal.** A 5 s search every few moves is not free on mobile.

### Hybrid (recommended)

- Start a client worker with a **0.5–1.0 s** budget for an instant/progress
  hint.
- If it returns `solved`, send the first move to the existing `/api/move`
  (server validation), and optionally verify the whole line through a new
  cheap `/api/verify-line` replay before the UI says “sure to win”.
- If it returns `unknown` or `lost`, ask the server for deep analysis. The
  Python solver produces the authoritative answer. The client can show its
  local result as advisory in the meantime.
- Keep the server async job as the fallback for slow devices, old browsers,
  workers disabled, or a user who wants the proof.

This preserves the engine invariant, gives the fast local UX, and avoids making
the JS solver the only brain. It also gives a clean migration path: if server
CPU later becomes the bottleneck, promote the client worker to the primary fast
path and keep the server for verification/deep proof.

## Do not do this

- **Do not use Pyodide.** The Python solver is small, but a Python-in-WASM
  runtime is tens of megabytes, slow to start, and a new supply-chain surface.
- **Do not push executable code from the server.** Serve a static ES module and
  a static worker. Dynamically delivered code is an XSS/tainting risk and buys
  nothing; a JSON budget/policy is enough.
- **Do not let the client decide legality or record a win.** Every move still
  goes through `/api/move`; the existing replay validation stays the authority.
- **Do not use a client `lost` for a leaderboard.** It can be a local UI hint,
  but the server must not store it as a verified result.
- **Do not add a build step or npm runtime dependency** just to ship the
  solver. Pure ES modules are enough for the measured speed.

## Progress bar and worker protocol

A best-first search has no meaningful “percent complete”. Do not fake one.

Use a **budget bar**, not a completion bar:

```
Hint pressed
  └─ worker.postMessage({ type: 'solve', state, budgetMs: 3000, maxNodes: 400000 })
       ├─ { type: 'progress', elapsedMs, nodes, attempt, bestFoundation }  every ~200 ms
       └─ { type: 'done', status, line, nodes, elapsedMs }
```

- The bar fills with `elapsedMs / budgetMs`, labelled **“searching locally —
  1.2 s / 3.0 s”**, plus nodes and the current best foundation count.
- If you want a more meaningful bar, switch the worker to iterative deepening
  and report `depth reached / depth cap`; that is more work than the current
  best-first/restarts strategy.
- Disable the Hint button while running; show **Cancel**. Cancellation is
  `worker.terminate()` followed by a fresh worker; no `SharedArrayBuffer`, no
  COOP/COEP headers.
- `role="progressbar"`, `aria-valuemin="0"`, `aria-valuemax={budgetMs}`,
  `aria-valuenow={elapsedMs}`; announce completion in an `aria-live="polite"`
  region. Respect `prefers-reduced-motion`.
- On `visibilitychange` to hidden: pause or abort, and say so. Do not let a
  background-throttled worker look like a hang.
- On mobile: pick the budget from `navigator.hardwareConcurrency` /
  `navigator.deviceMemory` (e.g. 1.5 s low-end, 3 s desktop), hard-cap at 5 s,
  and always offer Cancel.
- If the worker is unavailable (old browser, disabled), fall back to the server
  endpoint without changing the UI copy beyond “searching on the server”.

## Trust boundary: how “sure to win” stays true

The client solver is **advisory**. The server remains the authority:

1. The worker returns `solved` with a line.
2. The UI sends the **first move** to `/api/move`; the server validates it
   through `move_card`. A wrong move snaps back as usual.
3. For the “sure to win” label, verify the whole line before claiming it. Add a
   cheap `POST /api/verify-line` with `{seed, steps, line}`; the server replays
   the existing steps and then the line through `move_card` and returns
   `{valid, win}`. This is a replay, not a search: no budget, no CPU risk, and
   the line is only ~100–200 moves.
4. For `lost`, the client can show “local search proved this position lost” but
   the server cannot verify it cheaply. If a record/leaderboard depends on it,
   the server must run its own proof; otherwise label it local/advisory.
5. Never accept a board, a win, or a `lost` verdict from the client. The
   existing `{seed, steps}` replay path is the only way in.

This is the same pattern as the current rules mirror: the browser is fast and
optimistic, the server is the final word.

## Implementation plan

### Phase 0 — Probe (done)

- Pure JS compact solver in `scripts/js_solver_probe/`.
- Node benchmark, cross-language replay through `move_card`, measured numbers.

### Phase 1 — Pure JS module + parity tests (no UI)

- Move the compact state/move generator/search under
  `frontend/js/core/solver/` (pure modules, no DOM, node:test).
- Generate fixtures from Python: deal states, canonical child positions,
  autoplay-cascade results, known lines. Test JS `legalMoves` and autoplay
  against the fixtures.
- Add a node:test line-replay test that runs through a JS line and checks it
  wins; keep the Python `replay_line.py` check in CI as the authority.
- Acceptance: random-position child sets match Python; autoplay cascade
  matches; a JS line replays through `move_card`; no browser code yet.

### Phase 2 — Worker + progress + hint wiring

- Add a module worker (`new Worker(url, { type: 'module' })`) that imports the
  pure solver.
- Main thread: Hint starts the worker, shows the budget bar/Cancel, disables
  repeat presses. On done, apply the first move via the existing store/API path.
- Keep the server `/api/hint` as fallback and as the source of truth when the
  worker is unavailable/unknown.
- Extend `scripts/visual_check.py`: click Hint, assert the progress bar appears,
  the worker completes or cancels, no console errors, the returned move is
  legal, and the board is usable during the search.
- Acceptance: UI stays responsive for a 3 s search; Cancel stops it; a 2 s
  desktop run returns a legal move in ≥95 % of seeded deals; no source-grep
  assertions for geometry/progress.

### Phase 3 — Verification and deep fallback

- Add `POST /api/verify-line` (replay only) and use it before the UI says
  “sure to win”.
- Add the server async deep analysis (`/api/analyze`) for `unknown` and for a
  server-authoritative `lost`.
- Keep the client `lost` labelled advisory until the server confirms it.
- Acceptance: a forged/faulty JS line is rejected by `/api/move` or
  `/api/verify-line`; a client `lost` is not stored as a record; the server
  fallback is exercised when the worker is disabled.

### Phase 4 — Device-aware budgets and polish

- Budget from device hints; mobile cap; visibility pause; memory/state cap;
  cache per tab; cancel/restart worker.
- Acceptance: no worker runaway; no UI freeze; progress updates ≥4/s; battery
  budget documented; offline-after-load path works.

### Phase 5 — Optional full client-side / WASM

- Only if server CPU is the bottleneck and parity is proven. A Rust/C core
  compiled to both a Python extension and WASM would single-source the
  algorithm, but it adds a build step and a new language; do not start there.

## Testing and parity strategy

The existing `frontend/js/core/rules.js` is already a mirrors-only module. A
solver makes it load-bearing, so the tests must be stronger:

- **Python fixtures → JS tests.** Export random positions, legal child
  canonical keys, and autoplay-cascade results from Python; assert the JS move
  generator matches up to isomorphism.
- **Cross-language line replay.** Every JS line used in a test is replayed
  through `main.GameState.move_card`; the JS win check alone is not enough.
- **Browser audit.** The real gate for layout/interaction: progress bar,
  cancel, hint completion, legal move, no console errors; mobile viewport.
- **No new source-grep tests.** Extend `scripts/visual_check.py` as the project
  already does.

## Risks

| Risk | Mitigation |
| --- | --- |
| JS/Python rule divergence | Parity fixtures; cross-language replay; keep JS advisory |
| Mobile slower than desktop | Device-aware budget; Cancel; server fallback |
| Client `lost` untrusted | Label local; server proof for records/deep answer |
| Worker throttling / hang | `visibilitychange`, timeout, terminate/restart |
| Memory in visited set | `maxStates`; compact keys if needed |
| Two implementations to maintain | Limit JS to the fast hint; server owns deep/proof; or single-source via WASM later |
| Server-pushed code | Do not; serve a static module |
| UI jank | Worker only; no search on the main thread; progress via postMessage |

## Recommendation

**Build the hybrid, not the full client-only engine, first.**

1. Server async deep analysis gives the same “wait 2–5 s with a progress bar”
   UX, reuses the tested Python solver, and keeps `lost`/records authoritative.
2. Add the client worker as a fast local hint with the budget bar and Cancel.
   It is measured fast enough on desktop and removes most server CPU for the
   common case.
3. Verify the first move through `/api/move`; verify a claimed winning line
   through a cheap replay endpoint; keep a client `lost` advisory.
4. Only promote the JS solver to the primary brain if server CPU or offline use
   becomes the real constraint, and only with the parity suite in CI.

If the single goal is to reduce server load and the users are on desktop, the
client-only path is defensible: 99/100 at 2 s is a real number. If the goal is
“a hint I can trust on any device with the least new risk”, the server async job
is the better first move.

## Reproduce

```bash
uv run python scripts/js_solver_probe/gen_deals.py --seeds 1-100
node scripts/js_solver_probe/bench.mjs 1-100 2.0 300000
node scripts/js_solver_probe/export_line.mjs 1 2
uv run python scripts/js_solver_probe/replay_line.py --seed 1 --line scripts/js_solver_probe/line_1.json
```
