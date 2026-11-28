# HTTP API

All endpoints return JSON and are served by the same process as the table. The
server is the only authority on legality; the browser mirrors the rules just to
highlight legal targets without waiting for a round trip.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/deal` | New deal; body `{"seed": N}` optional |
| POST | `/api/move` | Validate and apply a move |
| POST | `/api/undo` | Undo the last user action |
| POST | `/api/redo` | Redo |
| POST | `/api/reset` | Back to the initial deal |
| GET | `/api/state` | Current state (also the container health probe) |
| GET | `/api/hint` | One concrete recommended move |
| POST | `/api/restore` | Restore a client-saved position |
| GET | `/api/check-win` | Win flag |
| GET | `/api/can-auto-resolve` | Can the game finish itself? |
| POST | `/api/auto-resolve` | Finish the game |
| GET | `/api/can-partial-resolve` | Is a safe foundation move available? |
| POST | `/api/partial-resolve` | Play all safe foundation moves |
| GET | `/api/solvability-status` | Position assessment (deadlocks, buried cards) |
| GET | `/api/solvability-path` | DFS horizon search (`depth`, `max_nodes`) |

## A move

```json
{"source_type": "tableau", "source_idx": 3, "target_type": "tableau",
 "target_idx": 5, "num_cards": 2, "auto_play": true}
```

`source_type`/`target_type` are one of `tableau`, `freecell`, `foundation`.

The response is the new state plus `moves`: every internal step taken, in
order, each with `card_ids` and an `auto` flag.

```json
{"tableau": [[...]], "freeCells": [...], "foundations": [...],
 "moves": [{"from": "tableau:3", "to": "tableau:5", "card_ids": ["hearts-9", "spades-8"], "auto": false},
           {"from": "tableau:5", "to": "foundation:2", "card_ids": ["hearts-9"], "auto": true}]}
```

The table animates that list, and a single `Ctrl+Z` reverts all of it: the move
endpoint records the history mark before the first mutation and calls
`collapse_history(mark)` so the auto-play cascade never becomes its own undo
step (`AGENTS.md`, rule 6).

## Errors

Illegal requests return `400` with `{"detail": "..."}`, for example
`Cannot auto-resolve: cards are blocked`. The browser turns that into a snap
back plus a status message; it never treats a local rule check as final.
