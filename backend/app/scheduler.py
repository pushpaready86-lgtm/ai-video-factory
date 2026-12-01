"""Publishing slots, due-item dispatch and the daily video limit. Pure logic with an injectable clock."""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone

from .agent1 import select_topic
from .db import Database, log_event
from .jobs import JobQueue

PLATFORMS = ("youtube", "instagram", "facebook")


def _tz(minutes: int) -> timezone:
    return timezone(timedelta(minutes=minutes))


def local_day_start(ts: float, tz_minutes: int) -> float:
    d = datetime.fromtimestamp(ts, _tz(tz_minutes))
    return d.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def next_slots(times: list[str], count: int, now: float, tz_minutes: int, daily_limit: int, existing: list[float] = ()) -> list[float]:
    """Next `count` free publish times for one platform. `times` are local 'HH:MM'. Honours a per-day limit."""
    if not times or count < 1 or daily_limit < 1:
        return []
    tz = _tz(tz_minutes)
    hm = sorted({tuple(int(x) for x in t.split(":")) for t in times})
    taken, per_day = set(existing), {}
    for e in existing:
        k = datetime.fromtimestamp(e, tz).date()
        per_day[k] = per_day.get(k, 0) + 1
    out, day = [], datetime.fromtimestamp(now, tz).date()
    for _ in range(90):
        for h, m in hm:
            ts = datetime(day.year, day.month, day.day, h, m, tzinfo=tz).timestamp()
            if ts <= now or ts in taken or per_day.get(day, 0) >= daily_limit:
                continue
            out.append(ts); taken.add(ts); per_day[day] = per_day.get(day, 0) + 1
            if len(out) == count:
                return out
        day += timedelta(days=1)
    return out


def add_schedule(db: Database, video_ref: str, platform: str, publish_at: float, clock=time.time) -> int:
    if platform not in PLATFORMS:
        raise ValueError(f"platform must be one of {PLATFORMS}")
    if publish_at <= clock():
        raise ValueError("publish time must be in the future")
    try:
        return db.execute("INSERT INTO schedule(video_ref,platform,publish_at,created_at) VALUES(?,?,?,?)",
                          (video_ref, platform, publish_at, clock())).lastrowid
    except Exception as e:
        if "UNIQUE" in str(e):
            raise ValueError("this video is already scheduled for that platform") from None
        raise


def scheduler_tick(db: Database, queue: JobQueue, now: float | None = None) -> int:
    """Queue a publish job for every due scheduled item. The job id is stored; 'published' is set only by the publisher."""
    now = now or time.time()
    n = 0
    for r in db.query("SELECT * FROM schedule WHERE status='scheduled' AND publish_at<=? ORDER BY publish_at", (now,)):
        jid = queue.enqueue("publish", {"schedule_id": r["id"], "video_ref": r["video_ref"], "platform": r["platform"]},
                            dedupe_key=f"publish:{r['video_ref']}:{r['platform']}", max_attempts=3)
        db.execute("UPDATE schedule SET status='queued', job_id=? WHERE id=?", (jid, r["id"]))
        n += 1
    return n


def videos_started_today(db: Database, now: float, tz_minutes: int) -> int:
    start = local_day_start(now, tz_minutes)
    return db.one("SELECT COUNT(*) AS n FROM jobs WHERE type='pipeline' AND status!='cancelled' AND created_at>=?", (start,))["n"]


def autopilot_tick(db: Database, queue: JobQueue, settings, now: float | None = None) -> str:
    """Start at most one pipeline run per call while under the daily limit. Off unless the 'autopilot' setting is '1'."""
    now = now or time.time()
    if db.get_setting("autopilot", "0") != "1":
        return "off"
    if videos_started_today(db, now, settings.tz_offset_minutes) >= settings.daily_video_limit:
        return "daily_limit_reached"
    cfg = json.loads(db.get_setting("autopilot_config", "{}") or "{}")
    ctx = {"style_id": cfg.get("style_id", "slideshow"), "format_preset": cfg.get("format_preset", "youtube_shorts"),
           "language": cfg.get("language", "en")}
    topic = select_topic(db, now)
    if topic is None:
        bucket = int(now // 3600)
        queue.enqueue("trend_refresh", {"countries": cfg.get("countries", ["IN"])}, dedupe_key=f"trend_refresh:{bucket}")
        return "refreshing_trends"
    queue.enqueue("pipeline", {"trend_id": topic["id"], "style": ctx}, dedupe_key=f"pipeline:{topic['id']}:{ctx['style_id']}:{ctx['language']}")
    log_event(db, "info", f"autopilot queued pipeline for trend {topic['id']}")
    return "queued"
