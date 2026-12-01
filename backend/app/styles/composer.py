"""Style-aware FFmpeg composer: scenes + narration -> MP4.

FFmpeg composes images and audio (pan/zoom, transitions, captions, colour grade).
It does NOT generate character animation. Where a style needs generated visuals,
the scenes you pass in are what appear, and the result says so in `warnings`.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .context import StyleContext
from .registry import dimensions

SOURCE_TYPES = {"template", "stock", "generated", "user"}
FPS = 25
FONT_BY_LANG = {"te": "Noto Sans Telugu", "hi": "Noto Sans Devanagari", "ta": "Noto Sans Tamil",
                "kn": "Noto Sans Kannada", "ml": "Noto Sans Malayalam"}


class RenderError(RuntimeError):
    pass


@dataclass
class Scene:
    image: Path
    duration: float
    text: str = ""                    # caption shown during this scene
    source_type: str = "template"     # template | stock | generated | user


@dataclass
class RenderResult:
    path: Path
    duration: float
    width: int
    height: int
    style_id: str
    visual_sources: list[str]
    warnings: list[str] = field(default_factory=list)


def _run(cmd: list[str], cwd: Path | None = None, timeout: int = 900) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise RenderError(f"{cmd[0]} timed out after {timeout}s") from e
    except FileNotFoundError as e:
        raise RenderError(f"{cmd[0]} is not installed") from e


def probe(path: Path) -> dict:
    p = _run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name,width,height",
              "-of", "json", str(path)], timeout=60)
    if p.returncode != 0:
        raise RenderError(f"ffprobe failed: {p.stderr.strip()[-300:]}")
    return json.loads(p.stdout)


def font_installed(family: str) -> bool:
    p = _run(["fc-list", family], timeout=20) if shutil.which("fc-list") else None
    return bool(p and p.returncode == 0 and p.stdout.strip())


def _ass_color(hex_rgb: str) -> str:
    return f"&H00{hex_rgb[5:7]}{hex_rgb[3:5]}{hex_rgb[1:3]}".upper().replace("&H", "&H")


def _ts(t: float) -> str:
    cs = int(round(t * 100)); h, cs = divmod(cs, 360000); m, cs = divmod(cs, 6000); s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def build_ass(scenes: list[Scene], sub: dict, size: tuple[int, int], font: str) -> str:
    w, h = size
    align = {"bottom": 2, "center": 5, "top": 8}[sub["position"]]
    size_px = max(10, int(h * sub["size_pct"]))
    margin_v = int(h * sub["margin_pct"]) if align != 5 else 0
    head = (
        "[Script Info]\nScriptType: v4.00+\n" f"PlayResX: {w}\nPlayResY: {h}\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{font},{size_px},{_ass_color(sub['primary'])},{_ass_color(sub['primary'])},"
        f"{_ass_color(sub['outline_color'])},&H64000000,{-1 if sub['bold'] else 0},0,0,0,100,100,0,0,1,"
        f"{sub['outline_px']},0,{align},{int(w * 0.06)},{int(w * 0.06)},{margin_v},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    fx = {"none": "", "fade": r"{\fad(200,200)}", "pop": r"{\fscx80\fscy80\t(0,180,\fscx100\fscy100)\fad(120,120)}"}[sub["animation"]]
    lines, t = [], 0.0
    for sc in scenes:
        if sc.text.strip():
            txt = sc.text.strip().replace("{", "(").replace("}", ")").replace("\n", r"\N")
            lines.append(f"Dialogue: 0,{_ts(t)},{_ts(t + sc.duration - 0.05)},Default,,0,0,0,,{fx}{txt}")
        t += sc.duration
    return head + "\n".join(lines) + "\n"


def _camera_expr(move: str, nf: int) -> tuple[str, str, str]:
    cy = "ih/2-(ih/zoom/2)"
    return {
        "static": ("1", "iw/2-(iw/zoom/2)", cy),
        "zoom_in": (f"1+0.25*on/{nf}", "iw/2-(iw/zoom/2)", cy),
        "zoom_out": (f"1.25-0.25*on/{nf}", "iw/2-(iw/zoom/2)", cy),
        "pan_right": ("1.2", f"(iw-iw/zoom)*on/{nf}", cy),
        "pan_left": ("1.2", f"(iw-iw/zoom)*(1-on/{nf})", cy),
    }[move]


def render(ctx: StyleContext, scenes: list[Scene], out_path: Path, audio: Path | None = None,
           ffmpeg: str = "ffmpeg", timeout: int = 900) -> RenderResult:
    """Compose a video in the selected style. Writes to a partial file, validates it, then moves it into place."""
    from .bridge import edit_plan
    c = ctx.resolve(); st = c.style; plan = edit_plan(c)
    if not scenes: raise RenderError("no scenes supplied")
    for i, sc in enumerate(scenes):
        if sc.source_type not in SOURCE_TYPES: raise RenderError(f"scene {i}: bad source_type '{sc.source_type}'")
        if not Path(sc.image).is_file(): raise RenderError(f"scene {i}: image not found: {sc.image}")
        if sc.duration < 0.5: raise RenderError(f"scene {i}: duration must be at least 0.5s")
    if audio is not None:
        if not Path(audio).is_file(): raise RenderError(f"audio not found: {audio}")
        if not any(s.get("codec_type") == "audio" for s in probe(Path(audio)).get("streams", [])):
            raise RenderError("audio file has no audio stream")

    W, H = dimensions(c.aspect, c.resolution)
    n, total = len(scenes), sum(s.duration for s in scenes)
    warnings: list[str] = []
    td = plan["transition_sec"] if n > 1 else 0.0
    td = min(td, 0.4 * min(s.duration for s in scenes)) if n > 1 else 0.0
    cams = ["static"] if not plan["kenburns"] else plan["camera"]
    trans = plan["transitions"]

    sources = sorted({s.source_type for s in scenes})
    if st.requires_external and "generated" not in sources:
        warnings.append(f"'{st.name}' normally needs generated visuals. This video uses {', '.join(sources)} visuals "
                        "with pan/zoom and transitions, not character animation.")
    if audio is None:
        warnings.append("No narration supplied; a silent audio track was added.")

    font = plan["subtitle"]["font"]
    if c.language in FONT_BY_LANG:
        if font_installed(FONT_BY_LANG[c.language]): font = FONT_BY_LANG[c.language]
        else: warnings.append(f"Font '{FONT_BY_LANG[c.language]}' not installed; {c.language} captions may not render.")

    out_path = Path(out_path); out_path.parent.mkdir(parents=True, exist_ok=True)
    partial = out_path.with_name(out_path.stem + ".partial.mp4")
    work = Path(tempfile.mkdtemp(prefix="avf_"))
    try:
        (work / "subs.ass").write_text(build_ass(scenes, plan["subtitle"], (W, H), font), encoding="utf-8")
        cmd = [ffmpeg, "-nostdin", "-y", "-loglevel", "error"]
        for s in scenes: cmd += ["-i", str(Path(s.image).resolve())]
        if audio is not None: cmd += ["-i", str(Path(audio).resolve())]
        else: cmd += ["-f", "lavfi", "-t", f"{total:.3f}", "-i", "anullsrc=r=44100:cl=stereo"]

        sw, sh = int(W * 1.5) // 2 * 2, int(H * 1.5) // 2 * 2
        fg = []
        for i, s in enumerate(scenes):
            clip_len = s.duration + (td if i < n - 1 else 0.0)
            nf = max(2, round(clip_len * FPS))
            z, x, y = _camera_expr(cams[i % len(cams)], nf)
            fg.append(f"[{i}:v]scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},"
                      f"zoompan=z='{z}':x='{x}':y='{y}':d={nf}:s={W}x{H}:fps={FPS},setsar=1,format=yuv420p[v{i}]")
        if n == 1:
            cur = "[v0]"
        elif td <= 0:
            fg.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[cat]"); cur = "[cat]"
        else:
            cur, elapsed = "[v0]", 0.0
            for i in range(1, n):
                elapsed += scenes[i - 1].duration
                fg.append(f"{cur}[v{i}]xfade=transition={trans[(i - 1) % len(trans)]}:duration={td:.3f}:offset={elapsed:.3f}[x{i}]")
                cur = f"[x{i}]"
        post = (plan["grade"] + "," if plan["grade"] else "") + "ass=subs.ass"
        fg.append(f"{cur}{post}[vout]")
        cmd += ["-filter_complex", ";".join(fg), "-map", "[vout]", "-map", f"{n}:a"]
        af = f"apad=whole_dur={total:.3f}" if audio is not None else "anull"
        cmd += ["-af", af, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
                "-r", str(FPS), "-c:a", "aac", "-b:a", "128k", "-t", f"{total:.3f}", "-movflags", "+faststart", str(partial)]
        p = _run(cmd, cwd=work, timeout=timeout)
        if p.returncode != 0:
            raise RenderError(f"ffmpeg failed: {p.stderr.strip()[-600:]}")

        info = probe(partial)
        vs = [s for s in info["streams"] if s["codec_type"] == "video"]
        au = [s for s in info["streams"] if s["codec_type"] == "audio"]
        dur = float(info["format"]["duration"])
        if not vs or vs[0]["codec_name"] != "h264" or (vs[0]["width"], vs[0]["height"]) != (W, H):
            raise RenderError("output video stream failed validation")
        if not au: raise RenderError("output has no audio stream")
        if abs(dur - total) > 0.6: raise RenderError(f"output duration {dur:.2f}s differs from expected {total:.2f}s")
        os.replace(partial, out_path)
        return RenderResult(out_path, dur, W, H, st.id, sources, warnings)
    finally:
        partial.unlink(missing_ok=True)
        shutil.rmtree(work, ignore_errors=True)
