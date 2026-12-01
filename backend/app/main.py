"""FastAPI layer. Business logic lives in the other modules; this file only exposes it over HTTP."""
from __future__ import annotations

import hmac
import json
import logging
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from pydantic import BaseModel, Field

from .config import Settings
from .db import Database, log_event
from .handlers import IMPLEMENTED_STAGES, PIPELINE_STAGES, make_handlers
from .jobs import JobQueue, Worker
from .providers import get_provider
from .scheduler import PLATFORMS, add_schedule, autopilot_tick, next_slots, scheduler_tick
from .styles import (FORMAT_PRESETS, Character, CharacterStore, StyleContext, StyleError, get_style, list_styles)

VERSION = "0.2.0"


class TrendRefreshIn(BaseModel):
    countries: list[str] = Field(default=["IN"], max_length=10)


class StyleIn(BaseModel):
    style_id: str
    format_preset: str | None = "youtube_shorts"
    language: str = "en"
    duration_sec: int | None = None
    character_ids: list[str] = []
    background: str | None = None


class ScriptGenIn(StyleIn):
    topic: str | None = Field(default=None, max_length=300)
    trend_id: int | None = None


class ScriptUpdateIn(BaseModel):
    title: str | None = None
    description: str | None = None
    hashtags: list[str] | None = None
    hook: str | None = None
    short_script: str | None = None
    long_script: str | None = None
    narration: str | None = None
    thumbnail_prompt: str | None = None


class ScheduleIn(BaseModel):
    video_ref: str = Field(max_length=200)
    platform: str
    publish_at: datetime


class AutopilotIn(StyleIn):
    enabled: bool
    countries: list[str] = ["IN"]


class CharacterIn(BaseModel):
    name: str = Field(max_length=80)
    description: str
    outfit: str = ""
    colors: list[str] = []
    reference_images: list[str] = []
    seed: int | None = None


def _style_ctx(m: StyleIn) -> StyleContext:
    ctx = StyleContext(m.style_id, format_preset=m.format_preset, language=m.language, duration_sec=m.duration_sec,
                       character_ids=m.character_ids, background=m.background)
    try:
        ctx.resolve()
    except StyleError as e:
        raise HTTPException(422, str(e)) from None
    return ctx


def _script_out(r: dict, full: bool = True) -> dict:
    body = json.loads(r["body"])
    out = {k: r[k] for k in ("id", "trend_id", "topic", "language", "style_id", "format_preset", "created_at", "updated_at")}
    out["is_mock"], out["edited"] = bool(r["is_mock"]), bool(r["edited"])
    out["title"] = body.get("title")
    if full:
        out["body"] = body
    return out


def create_app(settings: Settings | None = None, start_background: bool = True) -> FastAPI:
    settings = settings or Settings.from_env()
    if not settings.api_key and not settings.allow_no_auth:
        raise RuntimeError("AVF_API_KEY is not set. Set it (see .env.example) or set AVF_ALLOW_NO_AUTH=1 for local testing only.")
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    db = Database(settings.db_path); db.init()
    queue = JobQueue(db)
    worker = Worker(db, queue, settings, make_handlers(settings))
    stop = threading.Event()

    def sched_loop():
        while not stop.wait(15):
            try:
                scheduler_tick(db, queue); autopilot_tick(db, queue, settings)
            except Exception as e:
                log_event(db, "error", f"scheduler loop error: {e}")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        n = queue.recover_stale()
        if n:
            log_event(db, "warning", f"recovered {n} interrupted job(s)")
        if start_background:
            worker.start(); threading.Thread(target=sched_loop, daemon=True, name="avf-scheduler").start()
        yield
        stop.set(); worker.stop(); db.close()

    app = FastAPI(title="AI Video Factory API", version=VERSION, lifespan=lifespan,
                  description="Backend for AI Video Factory. All routes except /health need 'Authorization: Bearer <AVF_API_KEY>'.")
    app.state.db, app.state.queue, app.state.worker, app.state.settings = db, queue, worker, settings

    def require_key(authorization: str | None = Header(default=None)):
        if settings.allow_no_auth and not settings.api_key:
            return
        token = (authorization or "")[7:].strip() if (authorization or "").startswith("Bearer ") else ""
        if not token or not hmac.compare_digest(token.encode(), settings.api_key.encode()):
            raise HTTPException(401, "missing or invalid API key", headers={"WWW-Authenticate": "Bearer"})

    auth = [Depends(require_key)]

    @app.get("/health")
    def health():
        return {"status": "ok" if db.ping() else "degraded", "version": VERSION, "database": db.ping(),
                "queue_paused": queue.paused, "provider": settings.provider, "provider_is_mock": settings.provider == "mock",
                "time": time.time()}

    # ----- styles
    @app.get("/styles", dependencies=auth)
    def styles():
        return [{"id": s.id, "name": s.name, "engine": s.engine, "description": s.description, "visual_theme": s.visual_theme,
                 "palette": list(s.palette), "default_aspect": s.default_aspect, "requires_external": s.requires_external,
                 "supports_characters": s.supports_characters, "limitation": s.generation["note"]} for s in list_styles()]

    @app.get("/styles/{style_id}", dependencies=auth)
    def style_detail(style_id: str):
        try:
            return get_style(style_id).__dict__
        except StyleError as e:
            raise HTTPException(404, str(e)) from None

    @app.get("/formats", dependencies=auth)
    def formats():
        return FORMAT_PRESETS

    # ----- characters
    @app.post("/characters", dependencies=auth, status_code=201)
    def add_character(c: CharacterIn):
        from .styles.characters import slugify
        try:
            ch = Character(slugify(c.name), c.name, c.description, c.outfit, c.colors, c.reference_images, c.seed)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        CharacterStore(settings.data_dir / "characters.json").save(ch)
        return ch.__dict__

    @app.get("/characters", dependencies=auth)
    def characters():
        return [c.__dict__ for c in CharacterStore(settings.data_dir / "characters.json").list()]

    # ----- trends and scripts
    @app.get("/trends", dependencies=auth)
    def trends(limit: int = Query(50, ge=1, le=200)):
        return db.query("SELECT * FROM trends ORDER BY discovered_at DESC, score DESC LIMIT ?", (limit,))

    @app.post("/trends/refresh", dependencies=auth, status_code=202)
    def trends_refresh(b: TrendRefreshIn):
        return {"job_id": queue.enqueue("trend_refresh", {"countries": b.countries})}

    @app.post("/scripts/generate", dependencies=auth, status_code=202)
    def scripts_generate(b: ScriptGenIn):
        if not b.topic and not b.trend_id:
            raise HTTPException(422, "give a topic or a trend_id")
        ctx = _style_ctx(b)
        return {"job_id": queue.enqueue("script_generate", {"topic": b.topic, "trend_id": b.trend_id, "style": ctx.to_dict()})}

    @app.get("/scripts", dependencies=auth)
    def scripts(limit: int = Query(50, ge=1, le=200)):
        return [_script_out(r, full=False) for r in db.query("SELECT * FROM scripts ORDER BY id DESC LIMIT ?", (limit,))]

    @app.get("/scripts/{sid}", dependencies=auth)
    def script_get(sid: int):
        r = db.one("SELECT * FROM scripts WHERE id=?", (sid,))
        if not r:
            raise HTTPException(404, "script not found")
        return _script_out(r)

    @app.put("/scripts/{sid}", dependencies=auth)
    def script_update(sid: int, b: ScriptUpdateIn):
        r = db.one("SELECT * FROM scripts WHERE id=?", (sid,))
        if not r:
            raise HTTPException(404, "script not found")
        body = json.loads(r["body"]); body.update(b.model_dump(exclude_none=True))
        db.execute("UPDATE scripts SET body=?, edited=1, updated_at=? WHERE id=?", (json.dumps(body, ensure_ascii=False), time.time(), sid))
        return _script_out(db.one("SELECT * FROM scripts WHERE id=?", (sid,)))

    # ----- pipeline, autopilot
    @app.post("/pipeline/run", dependencies=auth, status_code=202)
    def pipeline_run(b: ScriptGenIn):
        ctx = _style_ctx(b)
        return {"job_id": queue.enqueue("pipeline", {"topic": b.topic, "trend_id": b.trend_id, "style": ctx.to_dict()}),
                "implemented_stages": [s for s in PIPELINE_STAGES if s in IMPLEMENTED_STAGES],
                "not_implemented_stages": [s for s in PIPELINE_STAGES if s not in IMPLEMENTED_STAGES]}

    @app.post("/autopilot", dependencies=auth)
    def autopilot(b: AutopilotIn):
        ctx = _style_ctx(b)
        db.set_setting("autopilot", "1" if b.enabled else "0")
        db.set_setting("autopilot_config", json.dumps({"style_id": ctx.style_id, "format_preset": ctx.format_preset,
                                                       "language": ctx.language, "countries": b.countries}))
        return {"enabled": b.enabled, "daily_video_limit": settings.daily_video_limit}

    # ----- jobs and queue
    @app.get("/jobs", dependencies=auth)
    def jobs(status: str | None = None, limit: int = Query(100, ge=1, le=500)):
        return queue.list(status, limit)

    @app.get("/jobs/{jid}", dependencies=auth)
    def job_get(jid: int):
        j = queue.get(jid)
        if not j:
            raise HTTPException(404, "job not found")
        return j

    @app.post("/jobs/{jid}/cancel", dependencies=auth)
    def job_cancel(jid: int):
        try:
            return {"status": queue.cancel(jid)}
        except KeyError:
            raise HTTPException(404, "job not found") from None

    @app.post("/jobs/{jid}/retry", dependencies=auth)
    def job_retry(jid: int):
        try:
            return {"status": queue.retry(jid)}
        except KeyError:
            raise HTTPException(404, "job not found") from None
        except ValueError as e:
            raise HTTPException(409, str(e)) from None

    @app.post("/queue/pause", dependencies=auth)
    def pause():
        queue.set_paused(True); return {"paused": True}

    @app.post("/queue/resume", dependencies=auth)
    def resume():
        queue.set_paused(False); return {"paused": False}

    @app.get("/logs", dependencies=auth)
    def logs(limit: int = Query(100, ge=1, le=500), level: str | None = None):
        if level:
            return db.query("SELECT * FROM logs WHERE level=? ORDER BY id DESC LIMIT ?", (level.lower(), limit))
        return db.query("SELECT * FROM logs ORDER BY id DESC LIMIT ?", (limit,))

    # ----- schedule
    @app.get("/schedule", dependencies=auth)
    def schedule_list():
        return db.query("SELECT * FROM schedule ORDER BY publish_at")

    @app.post("/schedule", dependencies=auth, status_code=201)
    def schedule_add(b: ScheduleIn):
        if b.publish_at.tzinfo is None:
            raise HTTPException(422, "publish_at needs a timezone offset, e.g. 2026-12-05T18:00:00+05:30")
        try:
            return {"id": add_schedule(db, b.video_ref, b.platform, b.publish_at.timestamp())}
        except ValueError as e:
            raise HTTPException(422, str(e)) from None

    @app.get("/schedule/slots", dependencies=auth)
    def schedule_slots(platform: str, times: str = "18:00", count: int = Query(5, ge=1, le=60), daily_limit: int = Query(1, ge=1, le=20)):
        if platform not in PLATFORMS:
            raise HTTPException(422, f"platform must be one of {PLATFORMS}")
        existing = [r["publish_at"] for r in db.query("SELECT publish_at FROM schedule WHERE platform=?", (platform,))]
        try:
            return {"slots": next_slots(times.split(","), count, time.time(), settings.tz_offset_minutes, daily_limit, existing)}
        except ValueError:
            raise HTTPException(422, "times must look like 18:00,21:30") from None

    # ----- dashboard
    @app.get("/stats", dependencies=auth)
    def stats():
        c = queue.counts()
        sched = lambda *st: db.one(f"SELECT COUNT(*) AS n FROM schedule WHERE status IN ({','.join('?' * len(st))})", st)["n"]
        return {"scripts": db.one("SELECT COUNT(*) AS n FROM scripts")["n"],
                "videos_generated": db.one("SELECT COUNT(*) AS n FROM jobs WHERE type='video_edit' AND status='succeeded'")["n"],
                "videos_scheduled": sched("scheduled", "queued"), "videos_published": sched("published"),
                "failed_jobs": c["failed"], "jobs": c, "queue_paused": queue.paused,
                "agents": {"trend_and_script": True, "video_creator": False, "voice": False, "editor_core_only": True, "publisher": False},
                "backend": "ok"}

    return app


def app_factory() -> FastAPI:     # uvicorn app.main:app_factory --factory
    from .config import load_dotenv
    from pathlib import Path
    load_dotenv(Path(".env"))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    return create_app()
