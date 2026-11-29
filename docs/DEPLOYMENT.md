# Deployment

FreeCell ships as a single container image: the FastAPI engine, the static
table, and nothing else. One process, one port, no secret. A volume is needed
only if you opt into server-side records (below).

```
ghcr.io/elmuz/freecell:latest  →  uvicorn main:app  →  :8000
```

## Stateless, on purpose

The server keeps no game. Every request carries the deal and the actions played
on it, and the engine replays them. Consequences:

- **Replicas are fine.** Nothing is shared between processes, so a second
  replica, a load balancer or a `docker compose scale` does not split a game.
- **Restarts cost nothing.** The browser re-posts its reference to
  `/api/restore` and continues exactly where it was.
- **Two players are two games.** No board is shared, so nobody can see or
  hijack someone else's table.
- **The browser holds the session** (`sessionStorage`, per tab). Settings and
  statistics live in `localStorage`, per browser. Nothing to back up - unless
  you enable records, the one opt-in exception.

What the server does enforce is a per-request budget (400 actions, 512 KiB body,
12-ply search depth, 240 requests/minute per client). Those caps are what keeps
a replay cheap; see [API.md](API.md#limits).

## Records (opt-in)

By default the server still forgets everything. Set one variable to keep a
scoreboard instead:

```bash
docker run -d --name freecell \
  -p 8090:8000 \
  -v freecell-data:/data \
  -e FREECELL_DB=/data/freecell.db \
  --restart unless-stopped \
  --read-only --tmpfs /tmp \
  ghcr.io/elmuz/freecell:latest
```

With the compose file, the named volume is already declared; enabling records
is just `FREECELL_DB=/data/freecell.db` in `.env` (or the environment).

What that buys: finished games are replayed by the engine and, if the action
list really wins, stored under a name. The win dialog offers to sign a result,
the status bar shows what the house remembers about the deal on the table, and
`Game -> Records...` shows two all-time boards (fewest moves, most games) plus
your own history. Names are asked once per browser and kept in `localStorage`.

What it costs, stated plainly:

- **One replica, again.** SQLite on a shared or network volume is corruption,
  not scaling. With records on, run exactly one instance; with records off,
  replicas are as interchangeable as before.
- **One write path.** WAL and a per-process lock; a second worker would be slow,
  not broken, but the image still runs one.
- **The clock is a claim.** Moves are recomputed from the replay, so they are
  verified. Time is what the browser reported (`time_verified = 0`) and ranks
  nothing: the boards order by moves and by games solved.
- **A name is a name.** There are no accounts and no tokens; on a family LAN a
  name is a signature, not a login. Do not expose records-enabled instances to
  the internet without the proxy from the next section.

Backups (never `cp` a live WAL database):

```bash
# SQLite's own backup API, from the running container, then copy it out.
docker exec freecell .venv/bin/python -c \
  'import sqlite3; s = sqlite3.connect("/data/freecell.db"); d = sqlite3.connect("/data/freecell-backup.db"); s.backup(d); d.close()'
docker cp freecell:/data/freecell-backup.db ./freecell-backup.db
docker exec freecell rm /data/freecell-backup.db
```

Or, from the host with the `sqlite3` CLI and a bind mount:
`sqlite3 /path/data/freecell.db ".backup '/path/freecell-$(date +%F).db'"`.

Restore by stopping the container, putting the backup back as
`/data/freecell.db`, and starting it again. Losing the file loses records, never
play: the game works exactly as before with `FREECELL_DB` unset.

## Exposing it beyond the LAN

The app has **no accounts of its own** and must not be the outermost layer. If
it is reachable from the internet, put these in front of it:

1. **TLS termination** and an **authenticating reverse proxy** (Caddy, Traefik,
   nginx + `auth_basic`, Authelia, your NAS's built-in proxy with SSO). The app
   assumes the proxy has already decided who the caller is.
2. `--proxy-headers` is already in the image entrypoint. Tell uvicorn which
   proxy addresses to believe: `FORWARDED_ALLOW_IPS` (comma-separated IPs or
   CIDRs; default is loopback only). A proxy in another container needs its
   network, for example `FORWARDED_ALLOW_IPS=172.16.0.0/12`.
3. `FREECELL_TRUST_PROXY=1` so the rate limiter keys on `X-Forwarded-For`
   instead of the proxy's address. **Only set it when a proxy overwrites that
   header** - otherwise any client can pick its own bucket.
4. Keep the rate limit. Default 240 requests/minute per client is generous for
   a human (a fast player makes ~1) and cheap for you:
   `FREECELL_RATE_LIMIT=120`.

The app already refuses to be framed (`frame-ancestors 'none'`,
`X-Frame-Options: DENY`), sends `nosniff`, `no-referrer`, a same-origin CSP, and
adds `Strict-Transport-Security` when it sees an `https` request (directly or
via a trusted `X-Forwarded-Proto`).

Nothing about the game is confidential - there is no board to leak and no user
record - so the risk being managed here is availability (CPU) and abuse of the
public URL, not data.

## Image tags

| Tag | Built from | Use it for |
| --- | --- | --- |
| `latest` | newest release tag | a stable deployment you do not want churning |
| `2.1.0`, `2.1` | release tags | pinning an exact version (recommended) |
| `edge` | every push to `main` | following development |
| `sha-abc1234` | one commit | reproducing a specific build |

Platforms: `linux/amd64` and `linux/arm64`. Images carry OCI labels, a
provenance attestation and a `HEALTHCHECK` that polls `/api/health`.

## Run it

```bash
docker run -d --name freecell \
  -p 8090:8000 \
  --restart unless-stopped \
  --read-only --tmpfs /tmp \
  --security-opt no-new-privileges \
  ghcr.io/elmuz/freecell:2.1.0
```

Or with the compose file in the repo root:

```bash
FREECELL_TAG=2.1.0 docker compose up -d
# with server-side records:
FREECELL_DB=/data/freecell.db FREECELL_TAG=2.1.0 docker compose up -d
```

| Variable | Default | Meaning |
| --- | --- | --- |
| `FREECELL_PORT` | `8090` | host port (compose only) |
| `FREECELL_TAG` | `latest` | image tag (compose only) |
| `FREECELL_TRUST_PROXY` | unset | believe `X-Forwarded-For` for rate limiting |
| `FREECELL_RATE_LIMIT` | `240` | requests/minute per client, `0` disables |
| `FREECELL_DB` | unset | SQLite path for records; unset means records are off |
| `FREECELL_RESULT_RATE` | `12` | result submissions/minute per client, `0` disables |
| `FREECELL_DATA` | `freecell-data` | named volume for `/data` (compose only) |
| `FREECELL_DEBUG` | unset | `1` enables engine tracing on stdout |
| `FORWARDED_ALLOW_IPS` | loopback | which proxies uvicorn trusts for `X-Forwarded-*` |

Nothing outside `/data` is written, so `--read-only` still costs nothing.
`/tmp` is a tmpfs for the interpreter; `/data` stays empty unless records are
enabled.

## Container stations (QNAP Container Station, Synology, Unraid, Portainer)

The image is public, so no registry credentials are needed.

QNAP Container Station 3:

1. **Applications → Create** and paste `compose.yaml`, or **Images → Pull**
   with `ghcr.io/elmuz/freecell:edge`.
2. Map container port `8000` to a free host port (the compose file suggests
   `8090`).
3. Leave the restart policy at *unless-stopped*. Map the `freecell-data`
   volume only if you enable records; otherwise there is nothing to mount.
4. Publish it through the NAS reverse proxy with auth and TLS, then set
   `FREECELL_TRUST_PROXY=1` and `FORWARDED_ALLOW_IPS` for that proxy.

Updating:

- **Manual (recommended for `edge`)**: *Applications → freecell → Recreate*
  with "pull latest image" ticked, or `docker compose pull && docker compose up -d`.
- **Automatic**: [Watchtower](https://containrrr.dev/watchtower/) with
  `--label-enable`; the compose file already carries
  `com.centurylinklabs.watchtower.enable=true`. Only worth it for
  `latest`/version tags.
- **Pinned**: stay on `2.1.0` and bump when you feel like it.

A recreate is a non-event now: the container holds no game, so a player
refreshes and continues. In-flight requests fail, which is one retry, not lost
progress.

## Building locally

```bash
make image      # docker build -t localhost/freecell:dev .
make smoke      # build, run, probe /api/health, replay a deal, reject a forged
                # list, write a record to /data and read it back after a restart
```

`scripts/smoke-container.sh IMAGE` also accepts an existing image and is used
verbatim by `.github/workflows/image.yml`. `DOCKER=podman` works for rootless
local runs.

## Troubleshooting

| Symptom | Cause |
| --- | --- |
| Pull denied / 404 | The GHCR package is private. Make it public in the package settings once; future tags inherit it. |
| `429 too many requests` behind a proxy | `FREECELL_TRUST_PROXY=1` is unset, so every player shares one bucket. |
| Every move says "out of date — reload", or `422` in the network tab | The page was loaded before an upgrade and is still running the old JavaScript. Hard-reload once (`Ctrl+Shift+R`). Since 2.0.1 responses carry `Cache-Control: no-cache`, so this cannot survive a normal reload. |
| `422` with `extra_forbidden` | A client still sends the v1 board instead of `{seed, steps}`. Hard-refresh the page. |
| `Records are disabled on this instance` | `FREECELL_DB` is unset. That is the default; set it to `/data/freecell.db` to opt in. |
| `Records are unavailable right now` | The path is not writable by uid 10001, or the volume is missing. Check `docker logs` (a DEBUG=1 run prints the driver error). |
| A game "disappears" after a reload | That tab's `sessionStorage` is gone (new tab, private window, cleared storage). Settings and statistics survive in `localStorage`. |
| Board is blank, `/api/health` answers | The `frontend/` tree was not copied next to `main.py` in the image build. |
| Card layout looks tiny on a portrait phone | Expected: eight columns on a 390 px width cap the cards at roughly 40 px. |
