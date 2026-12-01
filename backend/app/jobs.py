"""Persistent job queue with retry/backoff, cancellation, pause/resume and duplicate protection."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from typing import Callable

from .db import Database, dumps, log_event
from .errors import JobCancelled, PermanentError, TemporaryError

TERMINAL = ("succeeded", "failed", "cancelled")


def backoff(attempts: int, base: float = 5.0, cap: float = 300.0) -> float:
    return min(cap, base * (2 ** max(0, attempts - 1)))


def _row(r: dict | None) -> dict | None:
    if r is None:
        return None
    r = dict(r)
    for k in ("payload", "result"):
        r[k] = json.loads(r[k]) if r.get(k) else ({} if k == "payload" else None)
    r["cancel_requested"] = bool(r["cancel_requested"])
    return r


class JobQueue:
    def __init__(self, db: Database, clock: Callable[[], float] = time.time):
        self.db, self.clock = db, clock

    # --- pause / resume
    @property
    def paused(self) -> bool:
        return self.db.get_setting("queue_paused", "0") == "1"

    def set_paused(self, paused: bool) -> None:
        self.db.set_setting("queue_paused", "1" if paused else "0")

    # --- create
    def enqueue(self, type: str, payload: dict | None = None, *, dedupe_key: str | None = None, max_attempts: int = 3,
                run_after: float | None = None, parent_id: int | None = None) -> int:
        """Returns the job id. With a dedupe_key, an existing queued/running/succeeded job with that key is returned instead."""
        now = self.clock()
        try:
            cur = self.db.execute(
                "INSERT INTO jobs(type,payload,max_attempts,run_after,dedupe_key,parent_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                (type, dumps(payload or {}), max_attempts, run_after or 0, dedupe_key, parent_id, now, now))
            return cur.lastrowid
        except sqlite3.IntegrityError:
            existing = self.db.one("SELECT id FROM jobs WHERE dedupe_key=? AND status IN ('queued','running','succeeded')", (dedupe_key,))
            if existing:
                return existing["id"]
            raise

    # --- worker side
    def claim_next(self) -> dict | None:
        if self.paused:
            return None
        now = self.clock()
        with self.db.transaction():
            r = self.db.one("SELECT id FROM jobs WHERE status='queued' AND run_after<=? ORDER BY id LIMIT 1", (now,))
            if not r:
                return None
            self.db.execute("UPDATE jobs SET status='running', attempts=attempts+1, updated_at=? WHERE id=?", (now, r["id"]))
        return self.get(r["id"])

    def complete(self, job_id: int, result: dict | None = None) -> None:
        self.db.execute("UPDATE jobs SET status='succeeded', result=?, error=NULL, updated_at=? WHERE id=?",
                        (dumps(result or {}), self.clock(), job_id))

    def fail(self, job_id: int, error: str, *, retryable: bool = True, retry_after: float | None = None) -> str:
        """Returns the new status: queued (will retry), failed, or cancelled."""
        job = self.get(job_id)
        now = self.clock()
        if job["cancel_requested"]:
            status, run_after = "cancelled", job["run_after"]
        elif retryable and job["attempts"] < job["max_attempts"]:
            status, run_after = "queued", now + (retry_after if retry_after is not None else backoff(job["attempts"]))
        else:
            status, run_after = "failed", job["run_after"]
        self.db.execute("UPDATE jobs SET status=?, error=?, run_after=?, updated_at=? WHERE id=?", (status, error[:1500], run_after, now, job_id))
        return status

    def mark_cancelled(self, job_id: int) -> None:
        self.db.execute("UPDATE jobs SET status='cancelled', updated_at=? WHERE id=?", (self.clock(), job_id))

    # --- user controls
    def cancel(self, job_id: int) -> str:
        with self.db.transaction():
            job = self.get(job_id)
            if job is None:
                raise KeyError(job_id)
            if job["status"] == "queued":
                self.mark_cancelled(job_id)
                return "cancelled"
            if job["status"] == "running":
                self.db.execute("UPDATE jobs SET cancel_requested=1, updated_at=? WHERE id=?", (self.clock(), job_id))
                return "cancel_requested"
            return job["status"]

    def retry(self, job_id: int) -> str:
        """Manual retry of a failed or cancelled job. Resets the attempt counter."""
        job = self.get(job_id)
        if job is None:
            raise KeyError(job_id)
        if job["status"] not in ("failed", "cancelled"):
            raise ValueError(f"job is {job['status']}; only failed or cancelled jobs can be retried")
        try:
            self.db.execute("UPDATE jobs SET status='queued', attempts=0, run_after=0, cancel_requested=0, error=NULL, updated_at=? WHERE id=?",
                            (self.clock(), job_id))
        except sqlite3.IntegrityError:
            raise ValueError("an identical job is already queued, running or finished") from None
        return "queued"

    def recover_stale(self) -> int:
        """After a crash/restart, jobs left 'running' go back to the queue."""
        cur = self.db.execute("UPDATE jobs SET status='queued', error='recovered after restart', updated_at=? WHERE status='running'", (self.clock(),))
        return cur.rowcount

    # --- read
    def get(self, job_id: int) -> dict | None:
        return _row(self.db.one("SELECT * FROM jobs WHERE id=?", (job_id,)))

    def list(self, status: str | None = None, limit: int = 100) -> list[dict]:
        sql, p = "SELECT * FROM jobs", []
        if status:
            sql += " WHERE status=?"; p.append(status)
        return [_row(r) for r in self.db.query(sql + " ORDER BY id DESC LIMIT ?", (*p, limit))]

    def counts(self) -> dict:
        out = {s: 0 for s in ("queued", "running", "succeeded", "failed", "cancelled")}
        for r in self.db.query("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status"):
            out[r["status"]] = r["n"]
        return out

    def is_cancel_requested(self, job_id: int) -> bool:
        r = self.db.one("SELECT cancel_requested FROM jobs WHERE id=?", (job_id,))
        return bool(r and r["cancel_requested"])


class HandlerContext:
    def __init__(self, db, queue, settings, job_id):
        self.db, self.queue, self.settings, self.job_id = db, queue, settings, job_id

    def check_cancel(self) -> None:
        if self.queue.is_cancel_requested(self.job_id):
            raise JobCancelled()

    def log(self, level: str, msg: str) -> None:
        log_event(self.db, level, msg, self.job_id)


class Worker:
    def __init__(self, db, queue: JobQueue, settings, handlers: dict[str, Callable]):
        self.db, self.queue, self.settings, self.handlers = db, queue, settings, handlers
        self._stop, self._thread = threading.Event(), None

    def run_once(self) -> bool:
        job = self.queue.claim_next()
        if job is None:
            return False
        jid, ctx = job["id"], HandlerContext(self.db, self.queue, self.settings, job["id"])
        handler = self.handlers.get(job["type"])
        if handler is None:
            status = self.queue.fail(jid, f"no handler for job type '{job['type']}' (feature not implemented yet)", retryable=False)
            ctx.log("error", f"job {jid} {job['type']}: no handler")
            return True
        try:
            ctx.check_cancel()
            result = handler(job, ctx)
            if self.queue.is_cancel_requested(jid):
                ctx.log("warning", "finished after cancel request; result kept")
            self.queue.complete(jid, result)
            ctx.log("info", f"{job['type']} succeeded")
        except JobCancelled:
            self.queue.mark_cancelled(jid); ctx.log("warning", f"{job['type']} cancelled")
        except PermanentError as e:
            st = self.queue.fail(jid, str(e), retryable=False); ctx.log("error", f"{job['type']} {st}: {e}")
        except TemporaryError as e:
            st = self.queue.fail(jid, str(e), retry_after=e.retry_after); ctx.log("warning", f"{job['type']} {st}: {e}")
        except Exception as e:   # unexpected: retry up to max_attempts, never forever
            st = self.queue.fail(jid, f"{type(e).__name__}: {e}"); ctx.log("error", f"{job['type']} {st}: {type(e).__name__}: {e}")
        return True

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        def loop():
            while not self._stop.is_set():
                try:
                    busy = self.run_once()
                except Exception as e:      # keep the worker alive
                    log_event(self.db, "error", f"worker loop error: {e}")
                    busy = False
                if not busy:
                    self._stop.wait(self.settings.worker_poll_sec)
        self._thread = threading.Thread(target=loop, name="avf-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
