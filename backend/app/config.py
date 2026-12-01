from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(path: Path, env: dict | None = None) -> None:
    """Minimal .env reader (no dependency). Existing environment variables win."""
    env = os.environ if env is None else env
    if not Path(path).is_file():
        return
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env.setdefault(k.strip(), v.strip().strip('"').strip("'"))


@dataclass
class Settings:
    data_dir: Path = Path("data")
    api_key: str | None = None
    allow_no_auth: bool = False
    provider: str = "none"                 # none | mock | ollama | gemini
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2"
    gemini_key: str | None = None
    gemini_model: str = "gemini-2.0-flash"      # configurable; model names change, verify against Google's docs
    youtube_key: str | None = None
    trends_url: str = "https://trends.google.com/trending/rss?geo={geo}"   # configurable; verify before relying on it
    tz_offset_minutes: int = 330                # IST
    daily_video_limit: int = 3
    worker_poll_sec: float = 1.0
    http_timeout: float = 30.0

    @property
    def db_path(self) -> Path:
        return Path(self.data_dir) / "avf.sqlite3"

    @classmethod
    def from_env(cls, env: dict | None = None) -> "Settings":
        e = os.environ if env is None else env
        g = lambda k, d=None: e.get(k, d) or d
        return cls(
            data_dir=Path(g("AVF_DATA_DIR", "data")), api_key=g("AVF_API_KEY"),
            allow_no_auth=g("AVF_ALLOW_NO_AUTH", "0") == "1", provider=g("AVF_PROVIDER", "none").lower(),
            ollama_url=g("AVF_OLLAMA_URL", cls.ollama_url), ollama_model=g("AVF_OLLAMA_MODEL", cls.ollama_model),
            gemini_key=g("AVF_GEMINI_API_KEY"), gemini_model=g("AVF_GEMINI_MODEL", cls.gemini_model),
            youtube_key=g("AVF_YOUTUBE_API_KEY"), trends_url=g("AVF_TRENDS_URL", cls.trends_url),
            tz_offset_minutes=int(g("AVF_TZ_OFFSET_MINUTES", "330")), daily_video_limit=int(g("AVF_DAILY_VIDEO_LIMIT", "3")),
        )
