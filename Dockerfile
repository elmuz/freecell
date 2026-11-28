# syntax=docker/dockerfile:1
#
# FreeCell container image: the FastAPI engine plus the static table, one
# process, no volumes, no database, no secrets.
#
#   docker build -t localhost/freecell:dev .
#   docker run --rm -p 8000:8000 localhost/freecell:dev
#
# The engine keeps the game in a module-level singleton and serialises every
# mutation with a single asyncio.Lock, so the image runs exactly one uvicorn
# worker. Two workers would mean two different games behind the same URL.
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
COPY frontend ./frontend

RUN useradd --uid 10001 --user-group --create-home \
        --shell /usr/sbin/nologin freecell \
    && chown -R freecell:freecell /app
USER freecell

EXPOSE 8000

# /api/state is a read-only GET: safe to poll, and it proves the engine loaded.
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/state', timeout=2)"]

CMD [".venv/bin/uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
