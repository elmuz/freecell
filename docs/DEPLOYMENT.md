# Deployment

FreeCell ships as a single container image: the FastAPI engine, the static
table and nothing else. One process, one port, no volume, no database, no
secret to configure.

```
ghcr.io/elmuz/freecell:latest  →  uvicorn main:app  →  :8000
```

## One instance, on purpose

The engine keeps the live game in a module-level `GameState` and serialises
mutations with a single `asyncio.Lock`. Consequences, all of them deliberate:

- **One worker.** `uvicorn --workers 1`. N workers would serve N different
  games from the same URL.
- **One replica.** No load balancer, no horizontal scale-out, no Kubernetes
  scale target above 1.
- **A restart loses the live game.** The browser keeps the position, clock and
  statistics in `localStorage` and re-posts it to `/api/restore` on load, so a
  player refreshes and continues; the undo/redo history is gone.

Scaling this out would mean keying `GameState` per session ID plus sticky
routing. For a solitaire table, that is not worth doing.

## Image tags

| Tag | Built from | Use it for |
| --- | --- | --- |
| `latest` | newest release tag | a stable deployment you do not want churning |
| `1.0.0`, `1.0` | release tags | pinning an exact version (recommended) |
| `edge` | every push to `main` | following development |
| `sha-abc1234` | one commit | reproducing a specific build |

Platforms: `linux/amd64` (most x86 container stations and NAS boxes) and
`linux/arm64` (ARM models, Raspberry Pi, Apple silicon). Images carry OCI
labels, a provenance attestation and a `HEALTHCHECK` that polls
`/api/state`.

## Run it

```bash
docker run -d --name freecell \
  -p 8090:8000 \
  --restart unless-stopped \
  --read-only --tmpfs /tmp \
  --security-opt no-new-privileges \
  ghcr.io/elmuz/freecell:1.0.0
```

Or with the compose file in the repo root:

```bash
FREECELL_TAG=1.0.0 docker compose up -d
```

| Variable | Default | Meaning |
| --- | --- | --- |
| `FREECELL_PORT` | `8090` | host port (compose only) |
| `FREECELL_TAG` | `latest` | image tag (compose only) |
| `FREECELL_DEBUG` | unset | `1` enables engine tracing on stdout |

The app writes nothing, so `--read-only` costs nothing and catches accidental
file writes. The `/tmp` tmpfs is there for the interpreter, not the game.

## Container stations (QNAP Container Station, Synology, Unraid, Portainer)

The image is public, so no registry credentials are needed.

QNAP Container Station 3:

1. **Applications → Create** and paste `compose.yaml`, or **Images → Pull**
   with `ghcr.io/elmuz/freecell:edge`.
2. Map container port `8000` to a free host port (the compose file suggests
   `8090`).
3. Leave restart policy at *unless-stopped*. There is no volume to map and no
   environment variable you must set.

Updating:

- **Manual (recommended for `edge`)**: *Applications → freecell → Recreate*
  with "pull latest image" ticked, or over SSH:
  `docker compose pull && docker compose up -d`.
- **Automatic**: run [Watchtower](https://containrrr.dev/watchtower/) with
  `--label-enable`. The compose file already carries
  `com.centurylinklabs.watchtower.enable=true`; delete that label to exclude
  this container. Only worth it for `latest`/version tags — auto-updating
  `edge` will drop you into a half-finished feature.
- **Pinned**: stay on `1.0.0` and bump the tag when you feel like it.

Expect a second or two of downtime per update: the container is recreated and
the browser restores the saved position on reload.

## Exposure and security

- The app has **no authentication**. Keep it on the LAN, or put it behind your
  NAS reverse proxy with auth in front. Do not port-forward it to the internet.
- The browser talks to the same origin only, so there is no CORS configuration
  and no cookie or token to leak.
- Nothing is persisted server-side, so there is no data to protect beyond the
  game currently in memory.
- The container runs as UID 10001, non-root, with a read-only root filesystem.

## Building locally

```bash
make image      # docker build -t localhost/freecell:dev .
make smoke      # build, run, probe /api/state, /api/deal and index.html
```

`scripts/smoke-container.sh IMAGE` also accepts an existing image and is used
verbatim by `.github/workflows/image.yml`.

## Troubleshooting

| Symptom | Cause |
| --- | --- |
| Pull denied / 404 | The GHCR package is private. Make it public in the package settings once; then it stays public for future tags. |
| Two tabs show different games | More than one worker or replica is running. Use exactly one. |
| `Cannot auto-resolve` / `Cannot move` right after an update | The server restarted and dropped the position; reload the page to restore it from `localStorage`. |
| Board is blank, `/api/state` answers | The `frontend/` tree was not copied next to `main.py` in the image build. |
| Card layout looks tiny on a portrait phone | Expected: eight columns on a 390 px width cap the cards at roughly 40 px. |
