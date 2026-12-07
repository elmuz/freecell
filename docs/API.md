# HTTP API

The API is **stateless**: the server keeps no game. Every call carries the deal
and the actions played on it, the engine replays them, and the response is the
resulting board plus the action list to send next time.

That is what lets two tabs, two browsers, two replicas and a restarted
container all behave sanely - and it is why there is no session endpoint, no
cookie and no `/api/state`.

## The reference

```json
{
  "seed": 4242,
  "steps": [
    {"move": {"source_type": "tableau", "source_idx": 3, "target_type": "freecell",
              "target_idx": 0, "num_cards": 1},
     "auto": [{"source_type": "tableau", "source_idx": 6, "target_type": "foundation",
               "target_idx": 0, "num_cards": 1}]}
  ]
}
```

- `seed` is the deal (the Windows-style game number). `deal(seed)` is
  deterministic and frozen by a test.
- `steps` is one entry per **user action**: the move, plus the Ace/Two
  auto-play cascade it triggered. The cascade is recorded, not recomputed, so a
  saved game still replays correctly if the auto-play policy is tuned later.
- Every step is re-validated through `move_card()` during the replay, so a
  forged list is refused with `400` instead of producing an impossible board.

The reference is also the whole session state. The browser keeps it in
`sessionStorage`; a reload re-posts it to `/api/restore`.

## Endpoints

| Method | Path | Body | Returns |
| --- | --- | --- | --- |
| GET | `/api/health` | — | `{ok, version}`; no state, safe as a container probe |
| POST | `/api/deal` | `{seed?}` | state + `steps: []` |
| POST | `/api/restore` | reference | state (session resume) |
| POST | `/api/move` | reference + `move` + `auto_play` | state + `moves` + `steps` |
| POST | `/api/undo` | reference | state for `steps[:-1]` + `undone` |
| POST | `/api/redo` | reference + `action` | state for `steps + [action]` |
| POST | `/api/hint` | reference | `{move, message}` |
| POST | `/api/check-win` | reference | `{win}` |
| POST | `/api/can-auto-resolve` | reference | `{canAutoResolve}` |
| POST | `/api/auto-resolve` | reference | state + one action that finishes the game |
| POST | `/api/can-partial-resolve` | reference | `{canPartialResolve}` for the Ace/Two cascade |
| POST | `/api/partial-resolve` | reference | state + one action of automatic Ace/Two moves |
| POST | `/api/solvability-status` | reference | position assessment |
| POST | `/api/solvability-path` | reference + `depth` + `max_nodes` | horizon search result |
| GET | `/api/records/status` | — | `{enabled}`; never opens the database |
| POST | `/api/results` | `{name, seed, steps, elapsed_ms, hints_used?, undos?}` | `{player, result, duplicate, rank, seedBest}` |
| POST | `/api/seed-history` | `{seed, name?}` | `{plays, players, best, attempts, mine}` |
| POST | `/api/players/lookup` | `{name}` | `{player, games, bestMoves, bestTimeMs, recent}` |
| GET | `/api/leaderboard/{moves\|games}?limit=10` | — | `{board, rows}`; one row per player |

Everything that used to be a `GET` with implicit state is now a `POST` with an
explicit reference, because a URL cannot carry a game.

### State shape

`tableau`, `freeCells`, `foundations`, `gameNumber`, `seed`, `moveCount` (user
actions), `win`, `canUndo`, `canRedo` (always `false` from the server - the redo
stack lives in the browser), and `steps` (the reference to send back).

`moves`, when present, is the ordered list of atomic steps with `card_ids` and
an `auto` flag: what the table animates.

## Errors

| Status | Meaning |
| --- | --- |
| `400` | The request is well-formed but the engine refuses it: an illegal move, or a step list that does not replay |
| `413` | Body larger than 512 KiB |
| `422` | Not a valid request: unknown pile type, index out of range, seed or step count over the cap, unknown field |
| `429` | Rate limit hit (default 240 requests/minute per client; 12/minute for `/api/results`) |
| `503` | Records are disabled (`FREECELL_DB` unset) or the database is unusable; the game itself is unaffected |

`422` on unknown fields is deliberate: a client still sending a v1 board gets a
loud failure instead of silently losing the game.

## Limits

| Limit | Value | Why |
| --- | --- | --- |
| `steps` per request | 400 actions | a full game needs well under 200; bounds replay cost |
| `auto` per action | 60 steps | bounds a single cascade |
| `seed` | 0 – 999 999 | matches the game-number range |
| body | 512 KiB | bounds parse cost |
| `depth` / `max_nodes` | 12 / 20 000 | a public caller cannot turn a hint into a CPU burn |
| request rate | 240/min per client | the app has no accounts of its own |
| result rate | 12/min per client | a submission replays a whole game |
| name | 1-24 chars | letters/digits/space and `. ' - _`; stored display form is unique case-insensitively |
| elapsed_ms | 0 - 24 h | a longer FreeCell game is a typo |

## Records

Records are opt-in (`FREECELL_DB`). A submission is replayed exactly like a
move request: the action list must be legal *and* must win, or the answer is
`400`. Moves are computed by the server (`user_moves = len(steps)`); the client
does not get to claim them. `elapsed_ms` is stored with `time_verified = 0` and
ranks nothing. Repeating the same `(player, seed, action list)` is idempotent:
the answer is the existing row with `duplicate: true`.

## Cost

A request replays its action list: ~20 µs per atomic step, so a 200-action game
costs a few milliseconds. That is the price of holding no state, and it is the
reason the caps exist.
