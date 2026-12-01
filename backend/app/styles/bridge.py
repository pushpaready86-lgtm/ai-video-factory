"""Style-aware inputs for agents 1, 2 and 4 so the style survives the whole pipeline."""
from __future__ import annotations

from .characters import Character
from .context import StyleContext


def script_brief(ctx: StyleContext, characters: list[Character] | None = None) -> str:
    """Agent 1: prompt fragment appended to the script-writing prompt."""
    c = ctx.resolve(); st = c.style
    lines = [
        f"Video style: {st.name}. Theme: {st.visual_theme}.",
        f"Format: {c.aspect}, about {c.duration_sec} seconds, narration language: {c.language}.",
        "Scene rules:", *[f"- {r}" for r in st.scene_rules],
    ]
    if characters:
        lines += ["Recurring characters (do not change their look):", *[f"- {ch.prompt_block()}" for ch in characters]]
    if st.engine in ("stock",) or "factual" in " ".join(st.scene_rules).lower():
        lines.append("Only include claims that can be checked; list the source for each factual claim.")
    return "\n".join(lines)


def scene_visual_prompt(ctx: StyleContext, scene_text: str, index: int, characters: list[Character] | None = None) -> dict:
    """Agent 2: per-scene visual request. 'source_type' says what kind of visual is wanted."""
    c = ctx.resolve(); st = c.style
    bg = c.background or st.backgrounds[index % len(st.backgrounds)]
    parts = [scene_text.strip(), f"style: {st.name}, {st.visual_theme}", f"background: {bg}"]
    if characters:
        parts.append("characters: " + " | ".join(ch.prompt_block() for ch in characters))
    seeds = [ch.seed for ch in (characters or []) if ch.seed is not None]
    refs = [p for ch in (characters or []) for p in ch.reference_images]
    return {
        "prompt": ", ".join(parts),
        "negative": "inconsistent character, extra limbs, text artifacts, watermark",
        "aspect": c.aspect,
        "preferred_source": {"generated": "generated", "hybrid": "template", "stock": "stock", "template": "template"}[st.engine],
        "fallback_source": "template" if not st.requires_external else "user",
        "seed": seeds[0] if seeds else None,
        "reference_images": refs,
    }


def edit_plan(ctx: StyleContext) -> dict:
    """Agent 4: editing rules chosen from the style."""
    c = ctx.resolve(); st = c.style
    sub = {**st.subtitle, **c.subtitle_overrides}
    return {
        "style_id": st.id, "aspect": c.aspect, "resolution": c.resolution,
        "transitions": [c.transition] if c.transition else list(st.transitions),
        "transition_sec": st.edit["transition_sec"], "grade": st.edit["grade"],
        "kenburns": st.edit["kenburns"],
        "camera": [c.camera] if c.camera else list(st.camera),
        "subtitle": sub,
    }
