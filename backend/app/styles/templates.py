"""Free fallback visuals: template cards drawn with Pillow. These are NOT AI-generated artwork."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .registry import StyleSpec

_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/google-fonts/ofl/opensans/OpenSans[wdth,wght].ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
]


def _font(size: int) -> ImageFont.ImageFont:
    for p in _FONT_CANDIDATES:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _rgb(h: str) -> tuple[int, int, int]:
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def _gradient(size, c1, c2) -> Image.Image:
    w, h = size
    img = Image.new("RGB", size, c1)
    px = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(h - 1, 1)
        px.line([(0, y), (w, y)], fill=tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)))
    return img


def _wrap(draw, text, font, max_w) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur); cur = word
    if cur: lines.append(cur)
    return lines


def render_scene_card(style: StyleSpec, text: str, size: tuple[int, int], index: int, out: Path) -> Path:
    """Draw a text card for a scene using the style's palette and layout. Returns the PNG path."""
    w, h = size
    p0, p1, p2 = (_rgb(c) for c in style.palette)
    layout = style.template_layout
    if layout == "whiteboard":
        img = Image.new("RGB", size, (250, 250, 250)); fg = (25, 25, 25)
    elif layout == "typography":
        img = _gradient(size, p0, p2); fg = (255, 255, 255)
    elif layout == "news":
        img = _gradient(size, p0, tuple(max(0, c - 40) for c in p0)); fg = (255, 255, 255)
    else:
        a, b = (p0, p2) if index % 2 == 0 else (p2, p0)
        img = _gradient(size, a, b); fg = (255, 255, 255)
    d = ImageDraw.Draw(img)
    if layout == "news":
        d.rectangle([0, int(h * 0.72), w, int(h * 0.84)], fill=p1)
        d.rectangle([0, int(h * 0.84), w, int(h * 0.90)], fill=(255, 255, 255))
        font, y0 = _font(max(14, int(h * 0.06))), int(h * 0.735)
        d.text((int(w * 0.04), y0), text[:80], font=font, fill=(10, 10, 10))
    elif layout == "whiteboard":
        d.rectangle([int(w * .04), int(h * .04), int(w * .96), int(h * .96)], outline=p2, width=max(2, h // 120))
        font = _font(max(16, int(h * 0.055)))
        lines = _wrap(d, text, font, int(w * 0.8))
        y = (h - len(lines) * font.size * 1.3) / 2
        for ln in lines:
            d.text(((w - d.textlength(ln, font=font)) / 2, y), ln, font=font, fill=fg); y += font.size * 1.3
    else:
        font = _font(max(16, int(min(w, h) * 0.07)))
        lines = _wrap(d, text, font, int(w * 0.8))
        y = (h * 0.38) - len(lines) * font.size * 0.65
        for ln in lines:
            d.text(((w - d.textlength(ln, font=font)) / 2, y), ln, font=font, fill=fg); y += font.size * 1.3
        d.rectangle([int(w * .35), int(h * .8), int(w * .65), int(h * .8) + max(3, h // 100)], fill=p1)
    out = Path(out); out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "PNG")
    return out


def render_style_preview(style: StyleSpec, out: Path, size=(480, 270)) -> Path:
    """Template preview card for the Style Studio picker. Labelled so it is not mistaken for generated output."""
    render_scene_card(style, style.name, size, 0, out)
    img = Image.open(out); d = ImageDraw.Draw(img)
    d.text((8, size[1] - 20), "template preview, not AI generated", font=_font(12), fill=(255, 255, 255))
    for i, c in enumerate(style.palette):
        d.rectangle([size[0] - 90 + i * 28, 8, size[0] - 66 + i * 28, 32], fill=_rgb(c), outline=(255, 255, 255))
    img.save(out, "PNG")
    return Path(out)
