# Records: a server-side memory of finished games

Status: **P1-P4/P6 shipped, P5 deliberately deferred.** The decisions below
are the ones the owner made before implementation; the phase list records what
landed and what did not.

The app currently forgets everything except what one browser keeps in
`localStorage` (played/won/streak) and `sessionStorage` (the live deal). There is
no way to answer "who has solved deal 617?", "what is my best time?" or "did my
sister already play this one?". This document is the plan for adding that memory
without undoing what 2.0.0 achieved.

The original estimate was **7–10 working days** for P1-P5, of which the risky
part is not the database (SQLite is in the stdlib) but the identity model, the
integrity story and the deployment consequences.

## 0. Decisions taken

These are settled; the sections below explain them rather than reopen them.

1. **Opt-in.** `FREECELL_DB` unset (the default, and the compose default) means
   records are off and the app is exactly the stateless 2.0.0. Enabling them is
   one variable plus a volume.
2. **Names, no accounts.** A family LAN cabinet: a name is typed once per
   browser, remembered in `localStorage`, matched case-insensitively. No
   tokens, no passwords, no login. The threat model is two siblings, not the
   internet.
3. **Moves rank, time does not.** The boards are *fewest moves* and *most
   games solved*. `elapsed_ms` is stored and shown, labelled as the player's
   report. Undo counts are stored as telemetry for a future "clean run" board.
4. **Keep everything.** Every attempt is a row; at 2-3 players and ~100 games a
   month the table will stay in the low megabytes for years.

## 1. The product, in four sentences

1. You finish a game; the win dialog offers to record the result under a name.
2. The server replays the submitted action list, and only stores it if the
   replay actually wins — a forged result is impossible, a slow one is not.
3. The scoreboard answers "who won this deal, in how many moves, in what time",
   both globally and per deal, and shows your own history across games.
4. The name is asked once per browser, remembered in `localStorage`, editable.

## 2. What changes, and what does not

The project invariant — *the engine is the only authority, and the server holds
no game* — is preserved, because a record is not a game. The distinction the
implementation must keep:

| | Live game | Record |
| --- | --- | --- |
| Owner | the browser (`sessionStorage`) | the server (SQLite) |
| Lifetime | until the tab closes | forever, append-only |
| Authority | the engine, by replay | the engine, by replay **at submission** |
| Needed for play | yes | no |

Rules that follow from it:

- **The database is derived data.** Every row stores the seed and the full
  action list, so the stored verdict (`won`, `moves`) is recomputable. If two
  code versions disagree, the row can be re-verified; the schema does not have
  to be trusted, only the replay.
- **The database is optional.** `FREECELL_DB` unset or unwritable means the
  game works exactly as today and the Records menu says "records are disabled".
  No game endpoint may touch the DB, and no DB error may fail a move.
- **The database is private.** No board, no IP, no user agent, no session id is
  stored. The action list is needed to verify the result and to let a player
  re-watch it; nothing else is.

## 3. Submissions and integrity

`POST /api/results` with `{name, token?, seed, steps, elapsed_ms, hints_used?}`
goes through the same `_replay` + `move_card` path as every other endpoint, then:

```text
game = _replay(seed, steps)          # 400-action cap already enforced
if not game.is_win():    -> 400 "not a won game"
if duplicate of an existing row (same player, seed, sha256(steps)):
                         -> 200 {duplicate: true, result: <existing>}   # idempotent
else                     -> insert, return rank
```

What this buys and does not:

- **Moves are verified.** `user_moves = len(steps)`, `atomic_moves = len(steps) +
  sum(len(auto))`. A winning action list is a real solution; "fewest moves" is
  earned, not asserted.
- **Time is client-asserted.** The protocol is stateless, so the server never
  saw the game start. `elapsed_ms` is stored as `time_verified = 0` and the UI
  says so once, in small text. Three options were considered:

  | Option | Cost | Verdict |
  | --- | --- | --- |
  | Trust the client, label it | ~0 | **shipped**: `time_verified = 0`, no board ranks time |
  | HMAC "attempt ticket": `POST /api/ticket` → signed `{seed, issued_at, nonce}`; submit must present it, and elapsed must be ≥ `now - issued_at` minus skew; nonce burnt in the DB | ~1 day | **deferred (P5)**: only worth it if time ever ranks |
  | Account sessions with server-side start | breaks the invariant | reject |

  The ticket is pure HMAC on a secret (`FREECELL_SECRET`), so issuing one writes
  nothing. Only redemption writes, and only because a nonce must be burnt.
- **Hint and undo use cannot be verified** without making the server stateful.
  Store the client's `hints_used` as telemetry, never as a ranking claim, and
  never display it as a fact.
- **Cheating that stays possible:** a script that plays perfectly, or the future
  precomputed-solutions table (ROADMAP A5). Consequence to accept openly: this
  is a *history*, not an anti-cheat competition. The leaderboard is a record of
  what was submitted, re-verified as a legal win.

Store `steps` as `zlib.compress(json.dumps(...))` in a `BLOB`, with
`steps_sha256` alongside for dedupe. Measured on P1 with a representative
110-action win (1-3 auto moves per action): **26 KB of JSON, 1.4 KB compressed**
(19:1). At the owner's rate that is ~140 KB a month, ~1.7 MB a year; 10 000
games is ~15 MB. The retention question is therefore not about size.

## 4. Identity: a name, and nothing behind it

As shipped: a name is the identity.

- NFKC-normalised, trimmed, 1-24 chars from letters/digits/space/`-`/`_`/`.`;
  `name_key` (that string, space-collapsed and casefolded) is `UNIQUE`. The
  display keeps the casing of the first submission, so `ada` later appears as
  `Ada`.
- The browser remembers the name in `localStorage` (`freecell.player.v1`) and
  offers it prefilled on every win.
- No token, no password, no session. Anyone on the LAN can submit under a
  known name; on a household cabinet that is the accepted trade, and it is the
  reason records must stay behind the proxy when exposed (`DEPLOYMENT.md`).
- There is no self-service deletion endpoint. With a handful of players, an
  operator deleting a row is enough; do not build an account dashboard for
  this.

A token can be added later without a migration that invalidates the names: add
`token_sha256` (nullable), return it on the next submission, and check it when
present. Nothing else in the schema depends on the absent identity.

## 5. API surface

All new endpoints are `POST` except the read-only boards, to stay consistent with
the existing style and the request budget. New limits: name ≤ 24 chars, one
result per (player, seed, action-list) — retries are idempotent, not errors.

| Endpoint | Body | Answers |
| --- | --- | --- |
| `POST /api/results` | `{name, seed, steps, elapsed_ms, hints_used?, undos?}` | `{player, result, duplicate, rank, seedBest}` |
| `POST /api/seed-history` | `{seed, name?}` | `{seed, plays, players, best, attempts, mine}` |
| `GET /api/leaderboard/{board}` | `board = moves \| games`, `?limit=10` | `{board, rows}`: best game or games-solved per player |
| `POST /api/players/lookup` | `{name}` | `{player, games, bestMoves, bestTimeMs, recent[10]}` |
| `GET /api/records/status` | — | `{enabled}`; the UI's switch |
| `POST /api/ticket` | `{seed}` | not implemented (P5, deferred) |

`/api/seed-history` is the feature that pays for the schema: "you have played
this deal twice, your best is 96 moves / 4:31; 3 others solved it, best 88".
The frontend can call it when a deal lands.

Rate limiting: reuse `_allow`, with a stricter bucket for `POST /api/results`
(e.g. 12/minute) so a bot cannot fill the disk. `FREECELL_RATE_LIMIT` keeps its
meaning for the rest.

## 6. Schema (one file, versioned in code)

```sql
PRAGMA journal_mode = WAL;      -- readers never block the writer
PRAGMA busy_timeout = 5000;     -- one writer, short waits, never a 500
PRAGMA foreign_keys = ON;

CREATE TABLE schema_version (version INTEGER NOT NULL);
CREATE TABLE players (
  id            INTEGER PRIMARY KEY,
  name          TEXT NOT NULL,          -- display form, first casing wins
  name_key      TEXT NOT NULL UNIQUE,   -- NFKC + space-collapsed + casefold
  created_at    INTEGER NOT NULL
) STRICT;
CREATE TABLE results (
  id            INTEGER PRIMARY KEY,
  player_id     INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
  seed          INTEGER NOT NULL,
  steps_blob    BLOB NOT NULL,
  steps_sha256  BLOB NOT NULL,
  user_moves    INTEGER NOT NULL,
  atomic_moves  INTEGER NOT NULL,
  time_ms       INTEGER NOT NULL,
  time_verified INTEGER NOT NULL DEFAULT 0,
  hints_used    INTEGER,
  created_at    INTEGER NOT NULL,
  UNIQUE (player_id, seed, steps_sha256)
) STRICT;
CREATE INDEX results_seed ON results(seed, user_moves, time_ms);
CREATE INDEX results_player ON results(player_id, created_at);
CREATE INDEX results_rank_moves ON results(user_moves, time_ms, id);
CREATE INDEX results_rank_time ON results(time_ms, user_moves, id);
```

Migrations: a `MIGRATIONS: list[str]` of SQL applied in order inside a
transaction, keyed by `schema_version`. No Alembic, no ORM, no new dependency —
`sqlite3` is stdlib.

## 7. Deployment consequences (documented, not hidden)

This is where the plan costs more than it looks, because 2.0.0's selling point
was "no volume, replicas are fine".

- **A volume is now required for records.** `/data/freecell.db` + WAL + SHM, so
  the mount must be a real writable directory, and the image must `mkdir /data &&
  chown freecell` so a named volume inherits the right owner. `compose.yaml`
  keeps `read_only: true`; a mounted volume is writable regardless, and `/tmp`
  stays a tmpfs.
- **One replica again — only when the DB is enabled.** SQLite on a shared volume
  across replicas (or NFS) is corruption, not scaling. Document it next to the
  "replicas are fine" paragraph, with the two valid choices: one instance with a
  local volume, or records disabled and stateless replicas.
- **One worker** stays the default; WAL + `busy_timeout` makes the second worker
  merely slow, not broken, but do not promise it.
- **Backups**: `sqlite3 /data/freecell.db ".backup '/backup/freecell-$(date
  +%F).db'"` (or `VACUUM INTO`) — never `cp` a live WAL database. Add to
  `DEPLOYMENT.md` with a one-line restore procedure and a note that losing the
  DB loses records, never play.
- **Env**: `FREECELL_DB` (path; empty = records off), `FREECELL_SECRET` (P5
  ticket signing; unset = tickets disabled), `FREECELL_RESULT_RATE`.
- **Smoke test** (`scripts/smoke-container.sh`) gains: run with a tmpfs/volume at
  `/data`, submit a winning game, read it back, restart the container, read it
  again.
- Housekeeping this work exposes: `Dockerfile` and `compose.yaml` comments still
  say "the game lives in server memory / nothing to mount", and
  `docs/ARCHITECTURE.md` still describes the 1.x module-level `GameState` and
  `asyncio.Lock`. Both are already wrong today; fix them in P4 rather than
  wrapping new docs around stale ones.

## 8. Frontend surface

Small, and it must never block play:

1. **Win dialog** (`chrome.showWin`): the result plus a name field prefilled from
   `localStorage.freecell.player.v1`, "Record this game" and "No thanks". Success
   shows rank and best-for-this-deal. Offline/`503` shows "records unavailable"
   and keeps the game over screen intact.
2. **Status bar / deal**: after a deal, one line from `/api/seed-history` —
   "Deal #617: 4 played, best 88 moves / 3:12" — with a pointer to the board.
3. **Records dialog** (`Game → Records…`): tabs for Fewest moves / Best time /
   Most wins, plus "my games". `<dialog>`, plain DOM, `textContent` for names
   (never `innerHTML` with user data), same house style as Statistics.
4. **Menu additions**: `Game → Records…`; `Options → Ask before recording`
   (default on, `localStorage`). Keyboard shortcuts (help table) get the one new
   dialog key.
5. **Offline-first**: all record calls are fire-and-forget with a 5 s timeout; a
   failed submission is retried once from the win dialog, never silently from a
   timer.

## 9. Phases, with acceptance criteria

Ordered so each phase is shippable and reversible.

### P0 — Decide the three open questions (0.5 day) — **done**

Answers are in section 0.

1. Is the DB on by default in the shipped compose (volume + one replica) or
   opt-in (`FREECELL_DB` empty → records off)?
2. Tokens (name is claimable per browser) or names only (anyone can post as
   anyone)? Recommendation: tokens.
3. Is server-measured time (P5) worth a secret and a nonce table, or is
   "unverified time" an acceptable label forever?

### P1 — Engine-side verification and storage (2 days) — **done**

- New `records.py` module: connect/migrate/close, `verify_result()`,
  `insert_result()`, `seed_history()`, `leaderboard()`, `lookup_player()`,
  `claim_player()`.
- Called only from new endpoints; no import from the game path.
- Acceptance: pytest with `tmp_path` — a legal win inserts, an unwon list is
  refused (400), a malformed name/steps is 422, duplicate submission is
  idempotent, a second connection sees the committed row, WAL files exist;
  DB unset → every function returns "disabled" without raising.
- Record measured compressed bytes per win in this document.

### P2 — API, limits, degradation (1.5 days) — **done**

- The five endpoints above, strict `StrictModel`s, result-specific rate bucket,
  503 on write failure, no DB touch on any existing endpoint.
- Acceptance: `tests/test_records_api.py` — 404-free routing, name collision →
  `409`/`401` as designed, rate limit, size cap, no IP in any row, and a
  regression test that `/api/move` works with `FREECELL_DB` pointing at an
  unwritable path.

### P3 — Frontend (2 days) — **done**

- Win-dialog name prompt, seed-history line, Records dialog, menu entries,
  `localStorage.freecell.player.v1`.
- Acceptance: node tests for the formatting/retry helpers; `visual_check.py`
  gains: finish a seeded game programmatically (or stub the submit), prompt
  appears, name persists across reload, board opens, no console errors, name
  with `<script>` renders as text.

### P4 — Deployment (1 day) — **done**

- Dockerfile `/data` + ownership, compose volume + env, DEPLOYMENT.md
  (backup/restore, one-replica caveat), compose/Dockerfile/ARCHITECTURE comment
  fixes, image smoke test with a volume across a restart.
- Acceptance: `make image smoke` covers submit → restart → read; `docker compose
  up` with a named volume survives `down`/`up`; docs claim nothing the image
  does not do.

### P5 — Server-measured time (1–2 days, optional) — **deferred**

No board ranks time, so a ticket would protect a number nobody competes on.
`undos` and `hints_used` are stored now (nullable columns), which is the
groundwork for the "clean run" board the owner asked about later.

Original plan, kept for when it is wanted:

- `POST /api/ticket` (HMAC `{seed, issued_at, nonce}`), redemption burns the
  nonce, `time_verified = 1`, clock-skew tolerance ±30 s, disabled without
  `FREECELL_SECRET`.
- Acceptance: a result without a ticket is refused when tickets are enabled; a
  replayed ticket is refused; a client clock ahead of the server cannot beat
  `now - issued_at`; tickets disabled → P1 behaviour unchanged.

### P6 — Extras, only after P1–P4 are boring (1–2 days) — **partly done**

Shipped: the per-deal history endpoint and chip, the "My games" tab, the
most-games board. Deferred until asked: a per-deal page listing every attempt,
CSV export, and re-watching a stored solution (the action list is already
there).

Original list:

- Per-deal page ("all attempts on #617"), streak records, "most games played"
  board, CSV export, re-watch a stored solution (the action list is already
  there; the board can replay it).
- Reject until asked: achievements, comments, avatars, follow/like, a public
  profile page.

## 10. What we are not doing

- No Postgres/MariaDB, no ORM, no Alembic: one process, one file, stdlib only.
- No server-side game, session dict, cookie session, or endpoint that answers
  without `{seed, steps}`. The DB does not become a game store.
- No storing boards. Store the seed + action list; recompute the board.
- No client-supplied `moves`/`won` fields that the server does not recompute.
- No SQLite on a network share, and no promise that replicas work with records
  on. If someone needs both, that is the day to revisit the database choice.
- No blocking submission, no submission at all unless the player asks.
- No name `innerHTML`, no unbounded name, no unescaped leaderboard.

## 11. Answered questions

1. Default on or opt-in? **Opt-in**, both in the image and in `compose.yaml`.
2. Whose names are these? **A family LAN.** Real first names are fine; records
   stay behind the proxy if the instance is ever exposed.
3. Rank time before P5? **No.** Moves only; time is displayed, labelled, and
   ranks nothing. Undo counts are collected for a later clean-run board.
4. Retention? **Everything.** Two or three players, ~100 games a month.

## 12. Evidence

- `tests/test_records.py` — schema, identity, idempotence, ranking, degradation.
- `tests/test_records_api.py` — opt-in, verified/rejected submissions, caps,
  rate bucket, game endpoints unaffected by a broken database.
- `frontend/js/tests/records.test.js` — formatting, store wiring, failure path.
- `scripts/visual_check.py` — 9 browser checks: no Records UI when disabled,
  seed chip, both boards, win-dialog offer, recorded placement.
- `scripts/smoke-container.sh` — writes through the volume and reads the row
  back after a container restart.

Where the evidence lives:

- CI on `ba119b7`: Checks (3.13 and 3.14) plus the new `browser` job, green
  (runs 46270065296 on the branch, 46271032184 on `main`); the audit artifact is
  `browser-audit` (62 checks, 0 failed).
- Image run 46271032153 built and published `ghcr.io/elmuz/freecell:sha-ba119b7`
  and `:edge` (digest `sha256:6ce9ece1ad3d...`). Pulling that image and running
  it confirmed the contract end to end: `{"enabled":false}` and `503` by
  default, `{"enabled":true}` with `FREECELL_DB` + a volume, and `400` for an
  unwon submission.

Known loose end at that commit: `pyproject.toml` and `APP_VERSION` still say
`2.0.1`, so `X-App-Version` on the `edge` image reports the old version. The
release step - bump to `2.1.0` and tag `v2.1.0` - publishes the versioned tags.
