"""SQLite storage for pricing runs (an audit trail of every API call).

A new connection is opened per operation. SQLite connections must not be shared between
threads, and FastAPI runs sync endpoints in a thread pool. WAL mode plus a busy timeout lets
concurrent writers queue up instead of failing with 'database is locked'.
"""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS pricing_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT    NOT NULL,
    endpoint    TEXT    NOT NULL,
    engine      TEXT    NOT NULL,
    item_count  INTEGER NOT NULL,
    duration_ms REAL    NOT NULL,
    request     TEXT    NOT NULL,
    response    TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_runs_created ON pricing_runs (created_at);
"""


class Database:
    def __init__(self, path: str):
        self.path = path
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(SCHEMA)

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def record_run(self, endpoint, engine, item_count, duration_ms, request, response) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO pricing_runs (created_at, endpoint, engine, item_count, duration_ms, request, response) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(), endpoint, engine, item_count, duration_ms,
                 json.dumps(request, default=str), json.dumps(response, default=str)),
            )
            return cur.lastrowid

    def list_runs(self, limit: int = 20) -> list:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, created_at, endpoint, engine, item_count, duration_ms FROM pricing_runs "
                "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]

    def count_runs(self) -> int:
        with self._connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM pricing_runs").fetchone()[0]