"""Job handlers. Only Agent 1 stages exist so far; later stages are reported as not implemented, never faked."""
from __future__ import annotations

import json

from . import agent1
from .errors import (PermanentError, ProviderAuthError, ProviderError, ProviderNotConfigured, ProviderUnavailable,
                     QuotaError, TemporaryError)
from .providers import get_provider
from .styles import CharacterStore, StyleContext, StyleError

PIPELINE_STAGES = ["trend_discovery", "topic_selection", "script_generation", "video_creation", "voice_generation",
                   "video_editing", "quality_check", "scheduled_publishing", "publishing_report"]
IMPLEMENTED_STAGES = {"trend_discovery", "topic_selection", "script_generation"}


def make_handlers(settings, provider_factory=get_provider, fetcher=agent1.fetch_text):

    def trend_refresh(job, ctx):
        p = job["payload"]
        countries = [c.upper() for c in p.get("countries", ["IN"])]
        sources = p.get("sources", ["google_trends", "youtube"])
        inserted = dups = 0
        errors, skipped = [], []
        for country in countries:
            ctx.check_cancel()
            if "google_trends" in sources:
                try:
                    items = agent1.parse_trends_rss(fetcher(settings.trends_url.format(geo=country), settings.http_timeout), country)
                    i, d = agent1.store_trends(ctx.db, items); inserted += i; dups += d
                except TemporaryError as e:
                    errors.append(f"google_trends {country}: {e}")
            if "youtube" in sources:
                if not settings.youtube_key:
                    skipped.append("youtube: no API key configured"); continue
                try:
                    data = json.loads(fetcher(agent1.youtube_popular_url(settings.youtube_key, country), settings.http_timeout))
                    i, d = agent1.store_trends(ctx.db, agent1.parse_youtube_popular(data, country)); inserted += i; dups += d
                except (TemporaryError, ValueError) as e:
                    errors.append(f"youtube {country}: {str(e)[:150]}")
        for m in errors + skipped:
            ctx.log("warning", m)
        if errors and inserted == 0 and dups == 0:
            raise TemporaryError("; ".join(errors)[:600])
        return {"inserted": inserted, "duplicates": dups, "errors": errors, "skipped": skipped}

    def _make_script(job, ctx, topic: str, trend_id):
        pl = job["payload"]
        try:
            style = StyleContext.from_dict(pl["style"]); style.resolve()
            chars = CharacterStore(settings.data_dir / "characters.json").get_many(style.character_ids)
        except (StyleError, KeyError, TypeError) as e:
            raise PermanentError(f"invalid style or character settings: {e}") from None
        ctx.check_cancel()
        try:
            return agent1.generate_script(ctx.db, provider_factory(settings), topic, style, trend_id, chars)
        except (ProviderNotConfigured, ProviderAuthError) as e:
            raise PermanentError(str(e)) from None
        except QuotaError as e:
            raise TemporaryError(str(e), retry_after=900) from None
        except ProviderUnavailable as e:
            raise TemporaryError(str(e)) from None
        except ProviderError as e:
            raise PermanentError(str(e)) from None

    def _topic(ctx, pl):
        if pl.get("trend_id"):
            r = ctx.db.one("SELECT id,title FROM trends WHERE id=?", (pl["trend_id"],))
            if not r:
                raise PermanentError(f"trend {pl['trend_id']} not found")
            return r["title"], r["id"]
        if pl.get("topic"):
            return pl["topic"], None
        return None, None

    def script_generate(job, ctx):
        topic, tid = _topic(ctx, job["payload"])
        if not topic:
            raise PermanentError("give a topic or a trend_id")
        return {"script_id": _make_script(job, ctx, topic, tid)}

    def pipeline(job, ctx):
        topic, tid = _topic(ctx, job["payload"])
        if not topic:
            t = agent1.select_topic(ctx.db)
            if not t:
                raise PermanentError("no unused trend available; run a trend refresh first")
            topic, tid = t["title"], t["id"]
        sid = _make_script(job, ctx, topic, tid)
        ctx.log("info", f"pipeline: script {sid} created for '{topic}'")
        nxt = next(s for s in PIPELINE_STAGES if s not in IMPLEMENTED_STAGES)
        raise PermanentError(f"Script {sid} was created. Pipeline stopped before '{nxt}': that stage is not implemented in this version.")

    return {"trend_refresh": trend_refresh, "script_generate": script_generate, "pipeline": pipeline}
