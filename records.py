"""Server-side records of finished games: SQLite, opt-in, append-only.

This module is the *only* place that writes to disk. It stores no game: a row is
a seed plus the action list that won it, so the verdict it carries (`moves`) can
always be recomputed by the engine. The database is therefore derived data, not
an authority.

Design constraints, all deliberate:

- **Off by default.** No ``FREECELL_DB`` means the module raises
  :class:`RecordsDisabledError` and the app behaves exactly like 2.0.0. Records never
  gate play, and a broken database must not fail a move.
- **One file, no dependency.** ``sqlite3`` is stdlib. WAL + ``busy_timeout`` so a
  reader never blocks the writer; one process-wide connection behind a lock,
  because FastAPI runs sync endpoints in a thread pool.
- **Names, not accounts.** A name is claimed on first use and matched
  case-insensitively. There is no token and no password: this is a household
  cabinet, and the threat model is "two siblings, one LAN".
- **Every claim is re-checked by the caller.** ``record()`` receives moves that
  the API already computed by replaying the action list through ``move_card``.
  This module cannot launder an unverified result; it can only store it.
"""

from __future__ import annotations

import functools
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
import unicodedata
import zlib
from pathlib import Path
from typing import Any, Callable, Iterable, Optional, TypeVar

NAME_MAX = 24
NAME_MIN = 1
# Letters and digits in any script, plus the punctuation people actually type.
NAME_RE = re.compile(r"^[\w .'\-]+$", re.UNICODE)
MAX_ELAPSED_MS = 24 * 60 * 60 * 1000  # a FreeCell game longer than a day is a typo
MAX_LIMIT = 50
DEFAULT_LIMIT = 10

BOARDS = ("moves", "games")

# Versioned schema. Append new SQL strings, never edit an applied one.
MIGRATIONS: tuple[str, ...] = (
    """
    CREATE TABLE players (
        id         INTEGER PRIMARY KEY,
        name       TEXT NOT NULL,
        name_key   TEXT NOT NULL UNIQUE,
        created_at INTEGER NOT NULL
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
        undos         INTEGER,
        created_at    INTEGER NOT NULL,
        UNIQUE (player_id, seed, steps_sha256)
    ) STRICT;

    CREATE INDEX results_seed ON results(seed, user_moves, created_at);
    CREATE INDEX results_player ON results(player_id, created_at);
    CREATE INDEX results_moves ON results(user_moves, created_at, id);
    """,
)
SCHEMA_VERSION = len(MIGRATIONS)

T = TypeVar("T")


class RecordsError(RuntimeError):
    """Base class: something about the records store went wrong."""


class RecordsDisabledError(RecordsError):
    """No database is configured; the feature is off."""


class RecordsUnavailableError(RecordsError):
    """A database is configured but cannot be used right now."""


class InvalidNameError(ValueError):
    """The submitted player name is empty, too long or uses odd characters."""


def name_key(name: str) -> str:
    """Canonical form for identity: NFKC, collapsed spaces, casefolded."""
    return " ".join(unicodedata.normalize("NFKC", name).split()).casefold()


def normalise_name(name: str) -> str:
    """Validate a display name and return it trimmed, in its original casing."""
    cleaned = " ".join(unicodedata.normalize("NFKC", name or "").split())
    if len(cleaned) < NAME_MIN:
        raise InvalidNameError("a name is required")
    if len(cleaned) > NAME_MAX:
        raise InvalidNameError(f"a name is at most {NAME_MAX} characters")
    if not NAME_RE.match(cleaned):
        raise InvalidNameError("a name may use letters, digits, spaces and . ' - _")
    return cleaned


def _guard(fn: Callable[..., T]) -> Callable[..., T]:
    """Turn a driver or filesystem failure into RecordsUnavailableError."""

    @functools.wraps(fn)
    def wrapper(self: "Records", *args, **kwargs) -> T:
        try:
            return fn(self, *args, **kwargs)
        except (sqlite3.Error, OSError) as exc:
            raise RecordsUnavailableError(str(exc)) from exc

    return wrapper


class Records:
    """One SQLite file, one connection, one lock. Cheap and boring on purpose."""

    def __init__(self, path: str | Path, *, clock: Callable[[], float] = time.time) -> None:
        self.path = Path(path)
        self._clock = clock
        self._lock = threading.Lock()
        self._conn: Optional[sqlite3.Connection] = None

    # --------------------------------------------------------- connection

    def _connect(self) -> sqlite3.Connection:
        if self._conn is not None:
            return self._conn
        conn: Optional[sqlite3.Connection] = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.path, timeout=5.0, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA busy_timeout=5000")
            conn.execute("PRAGMA foreign_keys=ON")
            self._migrate(conn)
        except (sqlite3.Error, OSError) as exc:
            if conn is not None:
                conn.close()
            raise RecordsUnavailableError(str(exc)) from exc
        self._conn = conn
        return conn

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)")
        version = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_version").fetchone()[0]
        if version > len(MIGRATIONS):
            # A newer build wrote this file: refuse rather than run against a
            # schema this code does not know.
            raise sqlite3.OperationalError(f"records schema v{version} is newer than this build (v{len(MIGRATIONS)})")
        for index in range(version, len(MIGRATIONS)):
            try:
                conn.executescript(MIGRATIONS[index])
                conn.execute("INSERT INTO schema_version(version) VALUES (?)", (index + 1,))
                conn.commit()
            except sqlite3.Error:
                conn.rollback()
                raise

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    # ------------------------------------------------------------- players

    @staticmethod
    def _player_id(conn: sqlite3.Connection, name: str, now: int) -> tuple[int, str]:
        key = name_key(name)
        row = conn.execute("SELECT id, name FROM players WHERE name_key = ?", (key,)).fetchone()
        if row is not None:
            return int(row["id"]), str(row["name"])
        try:
            cursor = conn.execute("INSERT INTO players(name, name_key, created_at) VALUES (?, ?, ?)", (name, key, now))
            return int(cursor.lastrowid or 0), name
        except sqlite3.IntegrityError:
            # Lost a race with another thread claiming the same name.
            row = conn.execute("SELECT id, name FROM players WHERE name_key = ?", (key,)).fetchone()
            if row is None:  # pragma: no cover - only if the row vanished mid-insert
                raise
            return int(row["id"]), str(row["name"])

    # ------------------------------------------------------------- writing

    @_guard
    def record(
        self,
        *,
        name: str,
        seed: int,
        steps: Iterable[dict[str, Any]],
        elapsed_ms: int,
        hints_used: Optional[int] = None,
        undos: Optional[int] = None,
    ) -> dict[str, Any]:
        """Store one verified win. Idempotent for an identical action list."""
        display = normalise_name(name)
        if not 0 <= elapsed_ms <= MAX_ELAPSED_MS:
            raise ValueError("elapsed_ms out of range")
        actions = list(steps)
        if not actions:
            raise ValueError("an empty action list cannot be a win")

        payload = json.dumps(actions, separators=(",", ":"), sort_keys=True).encode("utf-8")
        digest = hashlib.sha256(payload).digest()
        blob = zlib.compress(payload, 9)
        user_moves = len(actions)
        atomic_moves = user_moves + sum(len(action.get("auto") or ()) for action in actions)
        now = int(self._clock())

        with self._lock:
            conn = self._connect()
            player_id, player_name = self._player_id(conn, display, now)
            duplicate = False
            try:
                cursor = conn.execute(
                    """
                    INSERT INTO results(
                        player_id, seed, steps_blob, steps_sha256, user_moves, atomic_moves,
                        time_ms, time_verified, hints_used, undos, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                    """,
                    (
                        player_id,
                        seed,
                        blob,
                        digest,
                        user_moves,
                        atomic_moves,
                        elapsed_ms,
                        hints_used,
                        undos,
                        now,
                    ),
                )
                result_id = int(cursor.lastrowid or 0)
            except sqlite3.IntegrityError:
                conn.rollback()
                row = conn.execute(
                    "SELECT id, user_moves, time_ms, created_at FROM results"
                    " WHERE player_id = ? AND seed = ? AND steps_sha256 = ?",
                    (player_id, seed, digest),
                ).fetchone()
                if row is None:  # pragma: no cover - defensive
                    raise
                result_id = int(row["id"])
                user_moves = int(row["user_moves"])
                elapsed_ms = int(row["time_ms"])
                now = int(row["created_at"])
                duplicate = True
            else:
                conn.commit()

            rank = self._moves_rank(conn, player_id)
            seed_best = self._seed_best(conn, seed)
            return {
                "player": {"id": player_id, "name": player_name},
                "result": {
                    "id": result_id,
                    "seed": seed,
                    "moves": user_moves,
                    "timeMs": elapsed_ms,
                    "createdAt": now,
                },
                "duplicate": duplicate,
                "rank": rank,
                "seedBest": seed_best,
            }

    @staticmethod
    def _moves_rank(conn: sqlite3.Connection, player_id: int) -> int:
        """1-based rank of a player's best game on the all-time moves board."""
        row = conn.execute(
            """
            WITH ranked AS (
                SELECT player_id, user_moves, created_at, id,
                       ROW_NUMBER() OVER (
                           PARTITION BY player_id ORDER BY user_moves, created_at, id
                       ) AS rn
                FROM results
            ), bests AS (SELECT * FROM ranked WHERE rn = 1)
            SELECT
                (SELECT COUNT(*) + 1 FROM bests
                 WHERE (user_moves, created_at, id) <
                       (SELECT user_moves, created_at, id FROM bests WHERE player_id = ?))
            """,
            (player_id,),
        ).fetchone()
        return int(row[0]) if row and row[0] is not None else 0

    @staticmethod
    def _seed_best(conn: sqlite3.Connection, seed: int) -> Optional[dict[str, Any]]:
        row = conn.execute(
            """
            SELECT p.name, r.user_moves, r.time_ms, r.created_at
            FROM results r JOIN players p ON p.id = r.player_id
            WHERE r.seed = ?
            ORDER BY r.user_moves, r.created_at, r.id
            LIMIT 1
            """,
            (seed,),
        ).fetchone()
        if row is None:
            return None
        return {"player": row["name"], "moves": row["user_moves"], "timeMs": row["time_ms"]}

    # ------------------------------------------------------------- reading

    @_guard
    def seed_history(self, seed: int, *, name: Optional[str] = None) -> dict[str, Any]:
        """Everything recorded about one deal, best attempt first."""
        with self._lock:
            conn = self._connect()
            totals = conn.execute(
                "SELECT COUNT(*) AS plays, COUNT(DISTINCT player_id) AS players FROM results WHERE seed = ?",
                (seed,),
            ).fetchone()
            rows = conn.execute(
                """
                SELECT p.name, r.user_moves, r.time_ms, r.created_at
                FROM results r JOIN players p ON p.id = r.player_id
                WHERE r.seed = ?
                ORDER BY r.user_moves, r.created_at, r.id
                LIMIT ?
                """,
                (seed, MAX_LIMIT),
            ).fetchall()
            mine = None
            if name:
                key = name_key(name)
                mine_row = conn.execute(
                    """
                    SELECT COUNT(*) AS games, MIN(r.user_moves) AS best_moves,
                           MIN(r.time_ms) AS best_time
                    FROM results r JOIN players p ON p.id = r.player_id
                    WHERE r.seed = ? AND p.name_key = ?
                    """,
                    (seed, key),
                ).fetchone()
                if mine_row is not None and mine_row["games"]:
                    mine = {
                        "games": int(mine_row["games"]),
                        "bestMoves": int(mine_row["best_moves"]),
                        "bestTimeMs": int(mine_row["best_time"]),
                    }
            attempts = [
                {
                    "player": row["name"],
                    "moves": row["user_moves"],
                    "timeMs": row["time_ms"],
                    "createdAt": row["created_at"],
                }
                for row in rows
            ]
            return {
                "seed": seed,
                "plays": int(totals["plays"]),
                "players": int(totals["players"]),
                "best": attempts[0] if attempts else None,
                "attempts": attempts,
                "mine": mine,
            }

    @_guard
    def leaderboard(self, board: str = "moves", limit: int = DEFAULT_LIMIT) -> dict[str, Any]:
        """One row per player: their best game, or how many games they won."""
        if board not in BOARDS:
            raise ValueError(f"unknown board: {board!r}")
        limit = max(1, min(int(limit), MAX_LIMIT))
        with self._lock:
            conn = self._connect()
            if board == "moves":
                rows = conn.execute(
                    """
                    WITH ranked AS (
                        SELECT r.player_id, p.name, r.seed, r.user_moves, r.time_ms, r.created_at, r.id,
                               ROW_NUMBER() OVER (
                                   PARTITION BY r.player_id
                                   ORDER BY r.user_moves, r.created_at, r.id
                               ) AS rn
                        FROM results r JOIN players p ON p.id = r.player_id
                    )
                    SELECT name, seed, user_moves, time_ms, created_at
                    FROM ranked WHERE rn = 1
                    ORDER BY user_moves, created_at, id
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
                entries = [
                    {
                        "player": row["name"],
                        "moves": row["user_moves"],
                        "seed": row["seed"],
                        "timeMs": row["time_ms"],
                        "createdAt": row["created_at"],
                    }
                    for row in rows
                ]
            else:
                rows = conn.execute(
                    """
                    SELECT p.name, COUNT(*) AS games, MIN(r.user_moves) AS best_moves,
                           MAX(r.created_at) AS last_at
                    FROM results r JOIN players p ON p.id = r.player_id
                    GROUP BY p.id
                    ORDER BY games DESC, last_at ASC, p.id ASC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
                entries = [
                    {
                        "player": row["name"],
                        "games": int(row["games"]),
                        "bestMoves": int(row["best_moves"]),
                        "lastAt": row["last_at"],
                    }
                    for row in rows
                ]
            return {
                "board": board,
                "rows": [{"rank": index + 1, **entry} for index, entry in enumerate(entries)],
            }

    @_guard
    def player(self, name: str) -> Optional[dict[str, Any]]:
        """Aggregate for one player, plus their most recent games."""
        key = name_key(name)
        with self._lock:
            conn = self._connect()
            row = conn.execute("SELECT id, name, created_at FROM players WHERE name_key = ?", (key,)).fetchone()
            if row is None:
                return None
            player_id = int(row["id"])
            summary = conn.execute(
                """
                SELECT COUNT(*) AS games, MIN(user_moves) AS best_moves,
                       MIN(time_ms) AS best_time, MAX(created_at) AS last_at
                FROM results WHERE player_id = ?
                """,
                (player_id,),
            ).fetchone()
            recent = conn.execute(
                """
                SELECT seed, user_moves, time_ms, created_at
                FROM results WHERE player_id = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 10
                """,
                (player_id,),
            ).fetchall()
            return {
                "player": {"id": player_id, "name": row["name"], "createdAt": row["created_at"]},
                "games": int(summary["games"]),
                "bestMoves": int(summary["best_moves"]),
                "bestTimeMs": int(summary["best_time"]),
                "lastAt": int(summary["last_at"]),
                "recent": [
                    {
                        "seed": entry["seed"],
                        "moves": entry["user_moves"],
                        "timeMs": entry["time_ms"],
                        "createdAt": entry["created_at"],
                    }
                    for entry in recent
                ],
            }

    @_guard
    def stats(self) -> dict[str, int]:
        """Row counts and file size, for the status endpoint and backups."""
        with self._lock:
            conn = self._connect()
            players = conn.execute("SELECT COUNT(*) FROM players").fetchone()[0]
            results = conn.execute("SELECT COUNT(*) FROM results").fetchone()[0]
            return {
                "players": int(players),
                "results": int(results),
                "bytes": int(self.path.stat().st_size) if self.path.exists() else 0,
            }


# ---------------------------------------------------------------------------
# Process-wide handle. The path is read from the environment once per call so a
# test (or a `FREECELL_DB` change in a reload) picks it up without a restart.
# ---------------------------------------------------------------------------

_instance: Optional[Records] = None
_instance_path: Optional[str] = None
_instance_lock = threading.Lock()


def configured_path() -> str:
    return (os.environ.get("FREECELL_DB") or "").strip()


def enabled() -> bool:
    return bool(configured_path())


def get_records() -> Records:
    """Return the store, raising RecordsDisabledError when records are off."""
    global _instance, _instance_path
    path = configured_path()
    if not path:
        raise RecordsDisabledError("records are disabled")
    with _instance_lock:
        if _instance is None or _instance_path != path:
            if _instance is not None:
                _instance.close()
            _instance = Records(path)
            _instance._connect()  # fail here, not on the first write mid-game
            _instance_path = path
        return _instance


def reset() -> None:
    """Drop the cached handle (tests change FREECELL_DB between cases)."""
    global _instance, _instance_path
    with _instance_lock:
        if _instance is not None:
            _instance.close()
        _instance = None
        _instance_path = None
