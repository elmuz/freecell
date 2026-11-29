#!/usr/bin/env bash
# Build the image, run it, and prove the engine and the table both answer.
#
#   scripts/smoke-container.sh            # build and smoke test
#   scripts/smoke-container.sh IMAGE      # smoke test an existing image
#   DOCKER=podman scripts/smoke-container.sh
#
# Used verbatim by .github/workflows/image.yml, so a green local run predicts
# the CI job.
set -euo pipefail

DOCKER="${DOCKER:-docker}"
IMAGE="${1:-localhost/freecell:smoke}"
NAME="freecell-smoke-$$"
PORT="${SMOKE_PORT:-8099}"

cleanup() {
    $DOCKER rm -f "$NAME" >/dev/null 2>&1 || true
    $DOCKER volume rm -f "$NAME-data" >/dev/null 2>&1 || true
}
trap cleanup EXIT

if [[ $# -eq 0 ]]; then
    echo "==> building $IMAGE"
    $DOCKER build -t "$IMAGE" .
fi

echo "==> starting $IMAGE on :$PORT (records on a named volume)"
$DOCKER run -d --name "$NAME" -p "$PORT:8000" --read-only --tmpfs /tmp \
    -v "$NAME-data:/data" -e FREECELL_DB=/data/freecell.db "$IMAGE" >/dev/null

for _ in $(seq 1 30); do
    if curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then
        break
    fi
    sleep 1
done

health=$(curl -fsS "http://127.0.0.1:$PORT/api/health")
grep -q '"ok":true' <<<"$health" || { echo "unhealthy /api/health: $health" >&2; exit 1; }

curl -fsS "http://127.0.0.1:$PORT/" | grep -qi 'freecell' \
    || { echo "index.html was not served by the container" >&2; exit 1; }

deal=$(curl -fsS -X POST -H 'content-type: application/json' \
    -d '{"seed": 42}' "http://127.0.0.1:$PORT/api/deal")
grep -q '"gameNumber":42' <<<"$deal" || { echo "deal failed: $deal" >&2; exit 1; }

# The stateless contract: a replayed reference must reproduce the board, and a
# step the engine would refuse must be rejected rather than trusted.
replay_a=$(curl -fsS -X POST -H 'content-type: application/json' \
    -d '{"seed": 42, "steps": []}' "http://127.0.0.1:$PORT/api/restore")
replay_b=$(curl -fsS -X POST -H 'content-type: application/json' \
    -d '{"seed": 42, "steps": []}' "http://127.0.0.1:$PORT/api/restore")
[ "$replay_a" = "$replay_b" ] || { echo "replaying seed 42 twice gave two boards" >&2; exit 1; }
cards=$(grep -o '"id":' <<<"$replay_a" | wc -l)
[ "$cards" -eq 52 ] || { echo "replayed board has $cards cards, expected 52" >&2; exit 1; }
code=$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'content-type: application/json' \
    -d '{"seed": 42, "steps": [{"move": {"source_type": "tableau", "source_idx": 0, "target_type": "foundation", "target_idx": 0}, "auto": []}]}' \
    "http://127.0.0.1:$PORT/api/restore")
[ "$code" = "400" ] || { echo "forged step list was not rejected (HTTP $code)" >&2; exit 1; }

# Records: opt-in via FREECELL_DB, replayed before they are stored, and durable
# across a restart. The row below is written through the store directly because
# a genuine 52-card win is a solver problem, not a smoke test; the API's own
# verification (an unwon list must be refused) is checked right before it.
status=$(curl -fsS "http://127.0.0.1:$PORT/api/records/status")
grep -q '"enabled":true' <<<"$status" || { echo "records not enabled: $status" >&2; exit 1; }
code=$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'content-type: application/json' \
    -d '{"name": "Smoke", "seed": 42, "elapsed_ms": 1000, "steps": [{"move": {"source_type": "tableau", "source_idx": 0, "target_type": "freecell", "target_idx": 0}, "auto": []}]}' \
    "http://127.0.0.1:$PORT/api/results")
[ "$code" = "400" ] || { echo "an unwon game was accepted (HTTP $code)" >&2; exit 1; }

$DOCKER exec "$NAME" .venv/bin/python -c \
    "import records; s = records.get_records(); s.record(name='Smoke', seed=42, steps=[{'move': {}, 'auto': []}], elapsed_ms=1000); print(s.stats())" \
    >/dev/null
history=$(curl -fsS -X POST -H 'content-type: application/json' -d '{"seed": 42}' \
    "http://127.0.0.1:$PORT/api/seed-history")
grep -q '"player":"Smoke"' <<<"$history" || { echo "seed history lost the row: $history" >&2; exit 1; }

$DOCKER restart "$NAME" >/dev/null
for _ in $(seq 1 30); do
    curl -fsS "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1 && break
    sleep 1
done
history=$(curl -fsS -X POST -H 'content-type: application/json' -d '{"seed": 42}' \
    "http://127.0.0.1:$PORT/api/seed-history")
grep -q '"player":"Smoke"' <<<"$history" \
    || { echo "the row did not survive a container restart: $history" >&2; exit 1; }

echo "==> runtime health"
$DOCKER inspect --format '{{.State.Health.Status}}' "$NAME" 2>/dev/null \
    || echo "no healthcheck reported yet"
echo "==> ok"
