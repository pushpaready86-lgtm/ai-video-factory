"""SQLite storage (stdlib). PostgreSQL is not implemented yet."""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from contextlib import contextmanager

SCHEMA_VERSION = 1
SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT NOT NULL, payload TEXT NOT NULL DEFAULT '{}',
  status TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL DEFAULT 3,
  run_after REAL NOT NULL DEFAULT 0, dedupe_key TEXT, error TEXT, result TEXT, parent_id INTEGER,
  cancel_requested INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS jobs_status ON jobs(status, run_after);
CREATE UNIQUE INDEX IF NOT EXISTS jobs_dedupe ON jobs(dedupe_key)
  WHERE dedupe_key IS NOT NULL AND status IN ('queued','running','succeeded');
CREATE TABLE IF NOT EXISTS trends(
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, norm_title TEXT NOT NULL UNIQUE, source TEXT NOT NULL,
  country TEXT, url TEXT, score REAL NOT NULL DEFAULT 0, discovered_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS scripts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, trend_id INTEGER, topic TEXT NOT NULL, language TEXT NOT NULL, style_id TEXT NOT NULL,
  format_preset TEXT, body TEXT NOT NULL, is_mock INTEGER NOT NULL DEFAULT 0, edited INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS schedule(
  id INTEGER PRIMARY KEY AUTOINCREMENT, video_ref TEXT NOT NULL, platform TEXT NOT NULL, publish_at REAL NOT NULL,
  status TEXT NOT NULL DEFAULT 'scheduled', job_id INTEGER, created_at REAL NOT NULL, UNIQUE(video_ref, platform));
CREATE TABLE IF NOT EXISTS logs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, level TEXT NOT NULL, job_id INTEGER, message TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


class Database:
    def __init__(self, path):
        self._lock = threading.RLock()
        self._depth = 0
        self._conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None, timeout=30)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.execute("PRAGMA busy_timeout=30000")
        try:
            self._conn.execute("PRAGMA journal_mode=WAL")
        except sqlite3.DatabaseError:
            pass

    def init(self) -> None:
        with self._lock:
            self._conn.executescript(SCHEMA)
            self.set_setting("schema_version", str(SCHEMA_VERSION))

    @contextmanager
    def transaction(self):
        with self._lock:
            if self._depth:
                yield self
                return
            self._conn.execute("BEGIN IMMEDIATE")
            self._depth = 1
            try:
                yield self
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            finally:
                self._depth = 0

    def execute(self, sql: str, params=()) -> sqlite3.Cursor:
        with self._lock:
            return self._conn.execute(sql, params)

    def query(self, sql: str, params=()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, params).fetchall()]

    def one(self, sql: str, params=()) -> dict | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        r = self.one("SELECT value FROM settings WHERE key=?", (key,))
        return r["value"] if r else default

    def set_setting(self, key: str, value: str) -> None:
        self.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

    def ping(self) -> bool:
        try:
            return self.one("SELECT 1 AS x")["x"] == 1
        except sqlite3.Error:
            return False

    def close(self) -> None:
        with self._lock:
            self._conn.close()


_log = logging.getLogger("avf")


def log_event(db: Database, level: str, message: str, job_id: int | None = None, clock=time.time) -> None:
    """Write to the workflow log table and the Python logger."""
    _log.log(getattr(logging, level.upper(), logging.INFO), "%s%s", f"[job {job_id}] " if job_id else "", message)
    db.execute("INSERT INTO logs(ts,level,job_id,message) VALUES(?,?,?,?)", (clock(), level.lower(), job_id, message[:2000]))


def dumps(o) -> str:
    return json.dumps(o, ensure_ascii=False)
