# syntax=docker/dockerfile:1
#
# FreeCell container image: the FastAPI engine plus the static table, one
# process, no secrets. The optional records database (SQLite) lives in /data
# and is off unless FREECELL_DB points at a file there.
#
#   docker build -t localhost/freecell:dev .
#   docker run --rm -p 8000:8000 localhost/freecell:dev
#
# The engine keeps no game: every request carries the deal and the actions
# played, and the server replays them, so two players never share a board.
# Without FREECELL_DB nothing is shared and replicas are interchangeable; with
# records enabled the SQLite file is the one piece of state, so run exactly one
# replica on a local volume (see docs/DEPLOYMENT.md).
#
# Base image pinned to the multi-platform index digest, not the mutable tag:
# a rebuild of the same revision cannot silently pick up a different Python.
# Refresh with `docker buildx imagetools inspect python:3.13-slim` and copy the
# Digest into PYTHON_IMAGE here and in .github/workflows/image.yml.

ARG PYTHON_IMAGE=python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7

FROM ${PYTHON_IMAGE}

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# BuildKit refuses variable expansion in `--from`, so the uv release tag is
# written out. Bump it together with the Dockerfile comment above.
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv

WORKDIR /app

# Dependencies first so the layer survives changes to the app itself.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project \
    && rm -rf /root/.cache

# main.py mounts StaticFiles(directory="frontend"), resolved against the
# working directory, so /app must hold the frontend tree next to it.
COPY main.py ./
COPY records.py ./
COPY frontend ./frontend

# /data is the only writable path, and only when records are enabled. Creating
# it here (owned by the runtime user) means a named volume inherits the right
# owner on first mount instead of failing on a read-only rootfs.
RUN useradd --uid 10001 --user-group --create-home \
        --shell /usr/sbin/nologin freecell \
    && mkdir -p /data \
    && chown -R freecell:freecell /app /data
USER freecell

EXPOSE 8000

# /api/health touches no game (there is none): safe to poll.
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2)"]

# --proxy-headers lets uvicorn believe X-Forwarded-* from the reverse proxy that
# terminates TLS, but only from the addresses in FORWARDED_ALLOW_IPS (default:
# loopback). Set it to the proxy's network when they are separate containers.
CMD [".venv/bin/uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--workers", "1", "--proxy-headers"]
