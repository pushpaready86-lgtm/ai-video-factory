"""StyleContext: the object that carries the chosen style through all five agents."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from .registry import FORMAT_PRESETS, StyleError, StyleSpec, get_style


@dataclass
class StyleContext:
    style_id: str
    format_preset: str | None = None
    aspect: str | None = None
    resolution: str | None = None
    language: str = "en"
    duration_sec: int | None = None
    character_ids: list[str] = field(default_factory=list)
    background: str | None = None
    camera: str | None = None                 # override; None = style's camera cycle
    transition: str | None = None             # override; None = style's transition cycle
    subtitle_overrides: dict[str, Any] = field(default_factory=dict)

    @property
    def style(self) -> StyleSpec:
        return get_style(self.style_id)

    def resolve(self) -> "StyleContext":
        """Return a copy with defaults filled in. Raises StyleError on invalid combinations."""
        st = get_style(self.style_id)
        c = StyleContext(**asdict(self))
        preset = None
        if c.format_preset is not None:
            if c.format_preset not in FORMAT_PRESETS:
                raise StyleError(f"unknown format preset '{c.format_preset}'")
            preset = FORMAT_PRESETS[c.format_preset]
            c.aspect = preset["aspect"]
        c.aspect = c.aspect or st.default_aspect
        if c.aspect not in st.aspects:
            raise StyleError(f"style '{st.id}' does not support aspect {c.aspect}")
        c.resolution = c.resolution or st.default_resolution
        if c.resolution not in st.resolutions and c.resolution != "240p":   # 240p = internal draft
            raise StyleError(f"style '{st.id}' does not support resolution {c.resolution}")
        if not c.duration_sec:   # default length shrinks to fit the format; an explicit too-long request still errors
            c.duration_sec = st.duration["default"]
            if preset and preset["max_seconds"]:
                c.duration_sec = max(st.duration["min"], min(c.duration_sec, preset["max_seconds"]))
        if not st.duration["min"] <= c.duration_sec <= st.duration["max"]:
            raise StyleError(f"duration {c.duration_sec}s outside {st.duration['min']}-{st.duration['max']}s for '{st.id}'")
        if preset and preset["max_seconds"] and c.duration_sec > preset["max_seconds"]:
            raise StyleError(f"duration {c.duration_sec}s exceeds {preset['max_seconds']}s for {preset['label']}")
        if c.character_ids and not st.supports_characters:
            raise StyleError(f"style '{st.id}' does not use recurring characters")
        if len(c.character_ids) > st.characters.get("max_characters", 0) and c.character_ids:
            raise StyleError(f"style '{st.id}' allows at most {st.characters['max_characters']} characters")
        if c.background and c.background not in st.backgrounds:
            raise StyleError(f"background '{c.background}' not offered by '{st.id}'")
        if c.camera and c.camera not in ("static", "zoom_in", "zoom_out", "pan_left", "pan_right"):
            raise StyleError(f"unknown camera move '{c.camera}'")
        if c.transition and c.transition not in st.transitions:
            raise StyleError(f"transition '{c.transition}' not offered by '{st.id}'")
        return c

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "StyleContext":
        return cls(**d)
