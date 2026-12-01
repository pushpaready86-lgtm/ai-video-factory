"""Agent 1: trend discovery, duplicate detection and style-aware script generation."""
from __future__ import annotations

import json
import math
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

from .db import Database, dumps
from .errors import TemporaryError
from .providers import LLMProvider
from .styles import Character, StyleContext, scene_visual_prompt, script_brief

LANGUAGES = {"te": "Telugu", "en": "English", "hi": "Hindi", "ta": "Tamil", "kn": "Kannada", "ml": "Malayalam"}


# ---------- fetching
def fetch_text(url: str, timeout: float = 30.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "ai-video-factory/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace")
    except Exception as e:
        raise TemporaryError(f"could not fetch {url.split('?')[0]}: {e}") from None


# ---------- trend parsing
def normalize_title(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", t.lower())).strip()


def _score_from_count(n: float) -> float:
    """Heuristic 0-100 from search traffic or views. Not a prediction of virality."""
    return round(min(100.0, math.log10(n + 1) * 16), 1)


def parse_trends_rss(xml_text: str, country: str) -> list[dict]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        raise TemporaryError(f"trend feed is not valid XML: {e}") from None
    out = []
    for item in root.iter("item"):
        f = {c.tag.split("}")[-1]: (c.text or "").strip() for c in item}
        if not f.get("title"):
            continue
        m = re.match(r"([\d,]+)", f.get("approx_traffic", ""))
        traffic = int(m.group(1).replace(",", "")) if m else 0
        out.append({"title": f["title"], "source": "google_trends", "country": country, "url": f.get("link") or None,
                    "score": _score_from_count(traffic)})
    return out


def parse_youtube_popular(data: dict, country: str) -> list[dict]:
    out = []
    for it in data.get("items", []):
        title = (it.get("snippet") or {}).get("title")
        if not title:
            continue
        views = int((it.get("statistics") or {}).get("viewCount", 0) or 0)
        out.append({"title": title, "source": "youtube", "country": country,
                    "url": f"https://www.youtube.com/watch?v={it.get('id', '')}", "score": _score_from_count(views)})
    return out


def youtube_popular_url(api_key: str, country: str, max_results: int = 25) -> str:
    return ("https://www.googleapis.com/youtube/v3/videos?part=snippet,statistics&chart=mostPopular"
            f"&regionCode={country}&maxResults={max_results}&key={api_key}")


# ---------- duplicate detection and storage
def _tokens(norm: str) -> set[str]:
    return {w for w in norm.split() if len(w) > 1}


def is_duplicate(db: Database, norm: str, recent: int = 300, threshold: float = 0.8) -> bool:
    if db.one("SELECT 1 AS x FROM trends WHERE norm_title=?", (norm,)):
        return True
    a = _tokens(norm)
    if not a:
        return False
    for r in db.query("SELECT norm_title FROM trends ORDER BY id DESC LIMIT ?", (recent,)):
        b = _tokens(r["norm_title"])
        if b and len(a & b) / len(a | b) >= threshold:
            return True
    return False


def store_trends(db: Database, items: list[dict], now: float | None = None) -> tuple[int, int]:
    """Returns (inserted, duplicates). Each row keeps its source and discovery time."""
    now = now or time.time()
    ins = dup = 0
    for it in items:
        norm = normalize_title(it["title"])
        if not norm or is_duplicate(db, norm):
            dup += 1
            continue
        db.execute("INSERT INTO trends(title,norm_title,source,country,url,score,discovered_at) VALUES(?,?,?,?,?,?,?)",
                   (it["title"], norm, it["source"], it.get("country"), it.get("url"), it.get("score", 0), now))
        ins += 1
    return ins, dup


def select_topic(db: Database, now: float | None = None, max_age_days: int = 3) -> dict | None:
    """Highest-scoring recent trend that has no script yet."""
    now = now or time.time()
    return db.one("SELECT * FROM trends WHERE discovered_at>=? AND id NOT IN (SELECT trend_id FROM scripts WHERE trend_id IS NOT NULL) "
                  "ORDER BY score DESC, id LIMIT 1", (now - max_age_days * 86400,))


# ---------- script generation
SYSTEM = ("You write original short-video scripts. Return only one JSON object, no markdown. "
          "Do not invent statistics, quotes or events. If unsure of a fact, leave it out.")


def build_prompt(topic: str, ctx: StyleContext, characters: list[Character] | None) -> tuple[str, int]:
    c = ctx.resolve()
    n = max(3, min(12, c.duration_sec // 8))
    lang = LANGUAGES.get(c.language, c.language)
    return (
        f"TOPIC: {topic}\nLANGUAGE: {lang}\nSCENE_COUNT: {n}\n{script_brief(c, characters)}\n"
        "Return JSON with keys: title, description, hashtags (list), hook, short_script, long_script, narration, "
        f"scenes (list of exactly {n} objects with key text), thumbnail_prompt. Write all viewer-facing text in {lang}."
    ), n


def extract_json(text: str) -> dict:
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        v = json.loads(t)
    except ValueError:
        i, j = t.find("{"), t.rfind("}")
        if i < 0 or j <= i:
            raise TemporaryError("model did not return JSON") from None
        try:
            v = json.loads(t[i:j + 1])
        except ValueError:
            raise TemporaryError("model returned malformed JSON") from None
    if not isinstance(v, dict):
        raise TemporaryError("model JSON is not an object")
    return v


_RISKY = re.compile(r"\b(guaranteed?|cures?|miracle|always|never|100%|proven|scientists say|studies show|breaking)\b", re.I)


def review_flags(body: dict) -> list[str]:
    """Heuristic checks only. A person should still read the script before publishing."""
    text = " ".join(str(body.get(k, "")) for k in ("hook", "short_script", "long_script", "narration"))
    flags = []
    if re.search(r"\d", text):
        flags.append("Contains numbers or dates: verify each against a source.")
    if m := _RISKY.search(text):
        flags.append(f"Absolute or sourced-sounding claim ('{m.group(0)}'): verify or soften.")
    if re.search(r"\b(said|according to)\b", text, re.I):
        flags.append("Attributes a statement to someone: confirm the quote and source.")
    return flags


def validate_script(raw: dict, expected_scenes: int) -> dict:
    need = ["title", "description", "hashtags", "hook", "short_script", "long_script", "narration", "scenes", "thumbnail_prompt"]
    missing = [k for k in need if k not in raw]
    if missing:
        raise TemporaryError(f"script JSON missing keys: {', '.join(missing)}")
    scenes = raw["scenes"]
    if not isinstance(scenes, list) or not scenes or not all(isinstance(s, dict) and str(s.get("text", "")).strip() for s in scenes):
        raise TemporaryError("script scenes must be a non-empty list of objects with text")
    tags = raw["hashtags"] if isinstance(raw["hashtags"], list) else str(raw["hashtags"]).split()
    tags = ["#" + str(t).lstrip("#").replace(" ", "") for t in tags if str(t).strip()]
    body = {k: str(raw[k]).strip() for k in need if k not in ("hashtags", "scenes")}
    body["hashtags"], body["scenes"] = tags, [{"text": str(s["text"]).strip()} for s in scenes]
    return body


def generate_script(db: Database, provider: LLMProvider, topic: str, ctx: StyleContext, trend_id: int | None = None,
                    characters: list[Character] | None = None, now: float | None = None) -> int:
    """Create and store a script. Raises provider errors or TemporaryError (bad model output). Returns script id."""
    c = ctx.resolve()
    prompt, n = build_prompt(topic, c, characters)
    raw = provider.generate(prompt, system=SYSTEM, json_mode=True)
    body = validate_script(extract_json(raw), n)
    for i, sc in enumerate(body["scenes"]):
        sc["index"] = i
        sc["visual"] = scene_visual_prompt(c, sc["text"], i, characters)
    body["review_flags"] = review_flags(body)
    body["style"] = c.to_dict()
    body["generated_by"] = provider.name + (" (MOCK, not real AI output)" if provider.is_mock else "")
    now = now or time.time()
    cur = db.execute("INSERT INTO scripts(trend_id,topic,language,style_id,format_preset,body,is_mock,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                     (trend_id, topic, c.language, c.style_id, c.format_preset, dumps(body), int(provider.is_mock), now, now))
    return cur.lastrowid
