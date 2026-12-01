"""Video Style Studio registry: loads, merges defaults and validates the 18 styles."""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

REGISTRY_PATH = Path(__file__).with_name("registry.json")

XFADE_ALLOWED = {
    "fade", "fadeblack", "fadewhite", "dissolve", "wipeleft", "wiperight", "wipeup", "wipedown",
    "slideleft", "slideright", "slideup", "slidedown", "circleopen", "circleclose", "radial",
    "zoomin", "pixelize", "hlslice", "vuslice", "smoothleft", "smoothright", "circlecrop", "rectcrop",
}
CAMERA_ALLOWED = {"static", "zoom_in", "zoom_out", "pan_left", "pan_right"}
ENGINES = {"template", "stock", "generated", "hybrid"}
SUBTITLE_ANIMATIONS = {"none", "fade", "pop"}
ASPECTS = {"9:16": (9, 16), "16:9": (16, 9), "1:1": (1, 1)}
# Short side in pixels. 240p is an internal draft size used by tests and previews.
RES_SHORT_SIDE = {"240p": 240, "480p": 480, "720p": 720, "1080p": 1080}

# max_seconds are conservative defaults, not official limits: platform limits change, so verify them.
FORMAT_PRESETS: dict[str, dict[str, Any]] = {
    "youtube_shorts": {"label": "YouTube Shorts", "aspect": "9:16", "max_seconds": 60},
    "instagram_reels": {"label": "Instagram Reels", "aspect": "9:16", "max_seconds": 90},
    "facebook_reels": {"label": "Facebook Reels", "aspect": "9:16", "max_seconds": 90},
    "youtube_long": {"label": "YouTube Long Video", "aspect": "16:9", "max_seconds": None},
    "square": {"label": "Square Video", "aspect": "1:1", "max_seconds": 60},
}


class StyleError(ValueError):
    """Raised for unknown styles or invalid style settings."""


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


@dataclass(frozen=True)
class StyleSpec:
    id: str
    name: str
    engine: str
    description: str
    visual_theme: str
    palette: tuple
    template_layout: str
    scene_rules: tuple
    characters: dict
    backgrounds: tuple
    camera: tuple
    transitions: tuple
    subtitle: dict
    default_aspect: str
    aspects: tuple
    resolutions: tuple
    default_resolution: str
    duration: dict
    generation: dict
    edit: dict

    @property
    def requires_external(self) -> bool:
        return bool(self.generation["requires_external"])

    @property
    def supports_characters(self) -> bool:
        return bool(self.characters.get("enabled"))


def _validate(d: dict) -> None:
    sid = d.get("id", "?")
    def bad(msg): raise StyleError(f"style '{sid}': {msg}")
    if d["engine"] not in ENGINES: bad("invalid engine")
    if len(d["palette"]) != 3 or not all(isinstance(c, str) and c.startswith("#") and len(c) == 7 for c in d["palette"]):
        bad("palette needs 3 #RRGGBB colours")
    if not d["transitions"] or not set(d["transitions"]) <= XFADE_ALLOWED: bad("invalid transitions")
    if not set(d["camera"]) <= CAMERA_ALLOWED: bad("invalid camera moves")
    if d["subtitle"]["animation"] not in SUBTITLE_ANIMATIONS: bad("invalid subtitle animation")
    if d["default_aspect"] not in d["aspects"] or not set(d["aspects"]) <= set(ASPECTS): bad("invalid aspects")
    if d["default_resolution"] not in d["resolutions"]: bad("invalid default resolution")
    du = d["duration"]
    if not (0 < du["min"] <= du["default"] <= du["max"]): bad("invalid duration range")
    g = d["generation"]
    if not g.get("note") or not g.get("free_fallback"): bad("generation needs note and free_fallback")
    if len(d["scene_rules"]) < 3: bad("needs at least 3 scene rules")


@lru_cache(maxsize=1)
def _load() -> dict[str, StyleSpec]:
    raw = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    defaults, out = raw["_defaults"], {}
    for item in raw["styles"]:
        d = _merge(defaults, item)
        _validate(d)
        if d["id"] in out:
            raise StyleError(f"duplicate style id {d['id']}")
        out[d["id"]] = StyleSpec(
            id=d["id"], name=d["name"], engine=d["engine"], description=d["description"],
            visual_theme=d["visual_theme"], palette=tuple(d["palette"]), template_layout=d["template_layout"],
            scene_rules=tuple(d["scene_rules"]), characters=d["characters"], backgrounds=tuple(d["backgrounds"]),
            camera=tuple(d["camera"]), transitions=tuple(d["transitions"]), subtitle=d["subtitle"],
            default_aspect=d["default_aspect"], aspects=tuple(d["aspects"]), resolutions=tuple(d["resolutions"]),
            default_resolution=d["default_resolution"], duration=d["duration"], generation=d["generation"], edit=d["edit"],
        )
    return out


def list_styles() -> list[StyleSpec]:
    return list(_load().values())


def get_style(style_id: str) -> StyleSpec:
    try:
        return _load()[style_id]
    except KeyError:
        raise StyleError(f"unknown style '{style_id}'") from None


def dimensions(aspect: str, resolution: str) -> tuple[int, int]:
    """Output (width, height), always even numbers."""
    if aspect not in ASPECTS or resolution not in RES_SHORT_SIDE:
        raise StyleError(f"bad aspect/resolution: {aspect} {resolution}")
    s, (aw, ah) = RES_SHORT_SIDE[resolution], ASPECTS[aspect]
    if aw == ah: w = h = s
    elif aw < ah: w, h = s, s * ah // aw
    else: w, h = s * aw // ah, s
    return w // 2 * 2, h // 2 * 2
