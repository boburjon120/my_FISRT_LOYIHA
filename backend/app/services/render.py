"""Pillow rendering: Christmas trees, greeting cards, prediction cards, gift cards.

All functions are pure (strings in -> PNG bytes out); callers pass already
translated text so rendering stays language-agnostic. DejaVu fonts cover Latin
(including Uzbek ‘ ’ characters) and Cyrillic.
"""
from __future__ import annotations

import io
import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app.config import get_settings

RGB = tuple[int, int, int]
FONT_DIRS = (
    "/usr/share/fonts/truetype/dejavu",
    "/usr/share/fonts/dejavu",
    "/usr/share/fonts/TTF",
    "/Library/Fonts",
    "C:/Windows/Fonts",
)
FONT_FILES = {
    "sans": "DejaVuSans.ttf",
    "sans_bold": "DejaVuSans-Bold.ttf",
    "serif_bold": "DejaVuSerif-Bold.ttf",
    "serif": "DejaVuSerif.ttf",
}

GOLD: RGB = (232, 193, 92)
SNOW: RGB = (245, 248, 255)


# --------------------------------------------------------------------------- helpers
@lru_cache(maxsize=64)
def font(kind: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    filename = FONT_FILES[kind]
    dirs = [get_settings().fonts_dir] if get_settings().fonts_dir else []
    for directory in [*dirs, *FONT_DIRS]:
        path = Path(directory) / filename
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default(size=size)


def hex_rgb(value: str) -> RGB:
    value = value.lstrip("#")
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


def gradient(size: tuple[int, int], top: RGB, bottom: RGB) -> Image.Image:
    w, h = size
    column = Image.new("RGB", (1, h))
    for y in range(h):
        k = y / max(1, h - 1)
        column.putpixel((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * k) for i in range(3)))  # type: ignore[arg-type]
    return column.resize((w, h))


def to_png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def wrap_text(draw: ImageDraw.ImageDraw, text: str, fnt, max_width: int) -> list[str]:  # type: ignore[no-untyped-def]
    text = "\n".join(renderable(line) for line in text.splitlines())
    lines: list[str] = []
    for paragraph in text.splitlines() or [""]:
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        line = ""
        for word in words:
            candidate = f"{line} {word}".strip()
            if draw.textlength(candidate, font=fnt) <= max_width:
                line = candidate
                continue
            if line:
                lines.append(line)
            # hard-split words longer than the line
            while draw.textlength(word, font=fnt) > max_width and len(word) > 1:
                cut = len(word)
                while cut > 1 and draw.textlength(word[:cut], font=fnt) > max_width:
                    cut -= 1
                lines.append(word[:cut])
                word = word[cut:]
            line = word
        if line:
            lines.append(line)
    return lines


def fit_text_block(
    draw: ImageDraw.ImageDraw, text: str, kind: str, max_width: int, max_height: int, start: int, minimum: int = 22
) -> tuple[list[str], ImageFont.FreeTypeFont | ImageFont.ImageFont, int]:
    size = start
    while True:
        fnt = font(kind, size)
        lines = wrap_text(draw, text, fnt, max_width)
        line_h = int(size * 1.35)
        if len(lines) * line_h <= max_height or size <= minimum:
            return lines, fnt, line_h
        size -= 2


def renderable(text: str) -> str:
    """Drop emoji / symbols outside the BMP that DejaVu cannot draw (they would show as boxes)."""
    out = "".join(ch for ch in text if ord(ch) <= 0xFFFF and ch not in "\ufe0f\u200d")
    return " ".join(out.split()) if out != text else out


def draw_centered(draw: ImageDraw.ImageDraw, y: int, text: str, fnt, fill, width: int, shadow: bool = True) -> None:  # type: ignore[no-untyped-def]
    text = renderable(text)
    tw = draw.textlength(text, font=fnt)
    x = (width - tw) / 2
    if shadow:
        draw.text((x + 2, y + 3), text, font=fnt, fill=(0, 0, 0, 140))
    draw.text((x, y), text, font=fnt, fill=fill)


def star_points(cx: float, cy: float, r_outer: float, r_inner: float, points: int = 5, rotation: float = -90):
    pts = []
    for i in range(points * 2):
        r = r_outer if i % 2 == 0 else r_inner
        a = math.radians(rotation + i * 180 / points)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def snowfall(img: Image.Image, seed: str, count: int = 160, color: RGB = SNOW) -> None:
    rnd = random.Random(seed)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    w, h = img.size
    for _ in range(count):
        x, y = rnd.uniform(0, w), rnd.uniform(0, h)
        r = rnd.choice([1.2, 1.6, 2.2, 3, 4])
        alpha = rnd.randint(90, 230)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(*color, alpha))
    img.alpha_composite(layer)


def glow(img: Image.Image, painter: Callable[[ImageDraw.ImageDraw], None], radius: int = 8) -> None:
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    painter(ImageDraw.Draw(layer))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(radius)))
    img.alpha_composite(layer)


def snowflake(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, fill, width: int = 2) -> None:  # type: ignore[no-untyped-def]
    for i in range(6):
        a = math.radians(i * 60)
        x2, y2 = cx + r * math.cos(a), cy + r * math.sin(a)
        d.line((cx, cy, x2, y2), fill=fill, width=width)
        for side in (-1, 1):
            bx, by = cx + r * 0.55 * math.cos(a), cy + r * 0.55 * math.sin(a)
            b = a + side * math.radians(40)
            d.line((bx, by, bx + r * 0.3 * math.cos(b), by + r * 0.3 * math.sin(b)), fill=fill, width=width)


# --------------------------------------------------------------------------- tree
@dataclass(frozen=True)
class TreeStyle:
    bg_top: str
    bg_bottom: str
    tree_dark: str
    tree_light: str
    lights: tuple[str, ...]
    star: str
    accent: str
    outline: str | None = None


TREE_STYLES: dict[str, TreeStyle] = {
    "classic": TreeStyle("#0b1530", "#1c2d5a", "#145c38", "#1f8a52", ("#ff4d4d", "#ffd166", "#ffffff"), "#ffd166", "#ffd166"),
    "golden": TreeStyle("#1a1206", "#3d2b0b", "#6b5413", "#b8912a", ("#fff1b8", "#ffd166", "#ffffff"), "#ffe08a", "#ffd166"),
    "ice": TreeStyle("#06152b", "#1a4a74", "#3d8cb8", "#8fd0ec", ("#ffffff", "#bfe9ff", "#e0f7ff"), "#e0f7ff", "#bfe9ff"),
    "emerald": TreeStyle("#03130e", "#0a3a2b", "#0b5e45", "#12a477", ("#ffd166", "#ffffff", "#7dffcf"), "#ffd166", "#e8c15c"),
    "neon": TreeStyle("#0a0420", "#200c40", "#0d2a1c", "#123d28", ("#ff3ea5", "#39ff88", "#33d6ff", "#fff35c"), "#fff35c", "#39ff88", outline="#39ff88"),
    "premium": TreeStyle("#060a17", "#141b3a", "#0d4a36", "#167a57", ("#e8c15c", "#fff6d5", "#e8c15c"), "#e8c15c", "#e8c15c", outline="#e8c15c"),
}

TREE_W, TREE_H = 900, 1200
_TIERS = ((330, 520, 250), (440, 700, 320), (590, 880, 400))  # (top_y, bottom_y, half_width)
_APEX_Y = 230


def decoration_slots(count: int = 36) -> list[tuple[int, int]]:
    """Deterministic ornament positions spread over the three tiers."""
    rows = [(380, 2), (440, 3), (500, 4), (560, 4), (620, 5), (680, 5), (740, 6), (800, 7)]
    cx = TREE_W // 2
    slots: list[tuple[int, int]] = []
    for y, n in rows:
        half = _half_width_at(y) - 45
        for i in range(n):
            x = cx - half + (2 * half) * (i + 0.5) / n
            slots.append((int(x), y + (12 if i % 2 else 0)))
    return slots[:count]


def _half_width_at(y: float) -> float:
    best = 0.0
    apex = _APEX_Y
    for top, bottom, half in _TIERS:
        start = apex if top == _TIERS[0][0] else top - 60
        if start <= y <= bottom:
            best = max(best, half * (y - start) / (bottom - start))
    return best


def draw_decoration(d: ImageDraw.ImageDraw, kind: str, x: float, y: float, r: float = 20) -> None:
    if kind == "ball":
        d.ellipse((x - r, y - r, x + r, y + r), fill=(214, 40, 57), outline=(255, 220, 140), width=2)
        d.ellipse((x - r * 0.5, y - r * 0.6, x - r * 0.1, y - r * 0.2), fill=(255, 255, 255, 200))
        d.rectangle((x - 4, y - r - 6, x + 4, y - r), fill=GOLD)
    elif kind == "star":
        d.polygon(star_points(x, y, r * 1.2, r * 0.5), fill=GOLD, outline=(255, 250, 220))
    elif kind == "bell":
        d.pieslice((x - r, y - r, x + r, y + r * 1.1), 180, 360, fill=GOLD)
        d.rectangle((x - r, y, x + r, y + r * 0.45), fill=GOLD)
        d.ellipse((x - 5, y + r * 0.35, x + 5, y + r * 0.35 + 10), fill=(140, 100, 20))
    elif kind == "candy":
        for i, color in enumerate([(255, 255, 255), (220, 30, 50)] * 3):
            seg = (x - r * 0.25, y - r + i * r * 0.33, x + r * 0.25, y - r + (i + 1) * r * 0.33)
            d.rectangle(seg, fill=color)
        d.arc((x - r * 0.25, y - r * 1.5, x + r * 0.75, y - r * 0.5), 180, 360, fill=(220, 30, 50), width=int(r * 0.45))
    elif kind == "gift":
        d.rectangle((x - r, y - r * 0.8, x + r, y + r), fill=(40, 120, 220), outline=(255, 255, 255), width=2)
        d.rectangle((x - 4, y - r * 0.8, x + 4, y + r), fill=GOLD)
        d.rectangle((x - r, y - 4, x + r, y + 4), fill=GOLD)
        d.ellipse((x - 12, y - r * 0.8 - 10, x, y - r * 0.8 + 2), outline=GOLD, width=3)
        d.ellipse((x, y - r * 0.8 - 10, x + 12, y - r * 0.8 + 2), outline=GOLD, width=3)
    elif kind == "snowflake":
        snowflake(d, x, y, r, fill=(230, 245, 255), width=3)
    elif kind == "heart":
        d.ellipse((x - r, y - r * 0.7, x, y + r * 0.2), fill=(255, 70, 120))
        d.ellipse((x, y - r * 0.7, x + r, y + r * 0.2), fill=(255, 70, 120))
        d.polygon([(x - r * 0.97, y - 0.1 * r), (x + r * 0.97, y - 0.1 * r), (x, y + r)], fill=(255, 70, 120))


def render_tree(
    *,
    theme: str,
    seed: str,
    title: str,
    subtitle: str,
    footer: str,
    decorations: Sequence[tuple[str, int]] = (),
) -> bytes:
    """Render a personal tree. `decorations` = [(kind, slot), ...]."""
    style = TREE_STYLES.get(theme, TREE_STYLES["classic"])
    img = gradient((TREE_W, TREE_H), hex_rgb(style.bg_top), hex_rgb(style.bg_bottom)).convert("RGBA")
    d = ImageDraw.Draw(img)
    cx = TREE_W // 2

    # moon glow & stars in the sky
    glow(img, lambda g: g.ellipse((690, 70, 800, 180), fill=(255, 250, 225, 160)), radius=25)
    rnd = random.Random(seed + "sky")
    for _ in range(40):
        x, y = rnd.uniform(0, TREE_W), rnd.uniform(0, 300)
        d.point((x, y), fill=(255, 255, 255))

    # snowy ground
    d.ellipse((-200, 980, TREE_W + 200, 1450), fill=(232, 240, 252))
    d.ellipse((-100, 1010, TREE_W + 100, 1450), fill=(246, 250, 255))

    # trunk
    d.rounded_rectangle((cx - 40, 870, cx + 40, 1010), radius=8, fill=(92, 58, 33))

    # tiers (dark back layer + lighter front)
    dark, light = hex_rgb(style.tree_dark), hex_rgb(style.tree_light)
    for i, (top, bottom, half) in enumerate(_TIERS):
        start = _APEX_Y if i == 0 else top - 60
        poly = [(cx, start)]
        scallops = 6 + i * 2
        for s in range(scallops + 1):
            x = cx + half - (2 * half) * s / scallops
            yy = bottom + (14 if s % 2 else 0)
            poly.append((x, yy))
        d.polygon(poly, fill=dark)
        inner = [(cx, start + 25), (cx + half * 0.55, bottom - 20), (cx - half * 0.15, bottom - 30)]
        d.polygon(inner, fill=light)
        if style.outline:
            d.line(poly + [poly[0]], fill=hex_rgb(style.outline), width=4, joint="curve")

    # garland lights along diagonal strings
    lights = [hex_rgb(c) for c in style.lights]
    bulbs: list[tuple[float, float, RGB]] = []
    for idx, (y1, y2) in enumerate(((330, 450), (480, 620), (650, 820))):
        h1, h2 = _half_width_at(y1) - 20, _half_width_at(y2) - 20
        n = 7 + idx * 3
        for k in range(n + 1):
            t = k / n
            x = (cx - h1) + t * ((cx + h2) - (cx - h1))
            y = y1 + t * (y2 - y1) + math.sin(t * math.pi) * 25
            bulbs.append((x, y, lights[k % len(lights)]))
    for a, b in zip(bulbs, bulbs[1:]):
        if abs(a[1] - b[1]) < 60:
            d.line((a[0], a[1], b[0], b[1]), fill=(30, 30, 30), width=2)

    def paint_bulbs(g: ImageDraw.ImageDraw) -> None:
        for x, y, c in bulbs:
            g.ellipse((x - 7, y - 7, x + 7, y + 7), fill=(*c, 255))

    glow(img, paint_bulbs, radius=7)

    # ornaments from friends
    slots = decoration_slots()
    deco_layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dd = ImageDraw.Draw(deco_layer)
    for kind, slot in decorations:
        if 0 <= slot < len(slots):
            x, y = slots[slot]
            draw_decoration(dd, kind, x, y)
    shadow = deco_layer.filter(ImageFilter.GaussianBlur(4))
    img.alpha_composite(Image.eval(shadow, lambda p: p // 2))
    img.alpha_composite(deco_layer)

    # star on top
    star_color = hex_rgb(style.star)
    glow(img, lambda g: g.polygon(star_points(cx, _APEX_Y - 10, 46, 19), fill=(*star_color, 255)), radius=14)

    snowfall(img, seed, count=170)

    d = ImageDraw.Draw(img)
    accent = hex_rgb(style.accent)
    draw_centered(d, 40, "QORBOBO 2027", font("serif_bold", 54), accent, TREE_W)
    title_font = font("serif_bold", 60)
    lines = wrap_text(d, title, title_font, TREE_W - 120)[:2]
    y = 1035
    for line in lines:
        draw_centered(d, y, line, title_font, (20, 35, 70), TREE_W, shadow=False)
        y += 66
    draw_centered(d, y + 2, subtitle, font("sans_bold", 30), (40, 70, 110), TREE_W, shadow=False)
    draw_centered(d, 120, footer, font("sans", 28), SNOW, TREE_W)
    return to_png(img)


# --------------------------------------------------------------------------- greeting cards
@dataclass(frozen=True)
class CardTemplate:
    bg_top: str
    bg_bottom: str
    accent: str
    text: str
    motif: str
    panel: bool = True


CARD_TEMPLATES: dict[str, CardTemplate] = {
    "snowy_night": CardTemplate("#0b1530", "#23396e", "#e8c15c", "#ffffff", "snowflakes"),
    "golden_luxury": CardTemplate("#120c03", "#3a2a09", "#f2cf6b", "#fff6dc", "gold_stars"),
    "emerald_forest": CardTemplate("#03140e", "#0d4734", "#e8c15c", "#f3fff9", "forest"),
    "ice_crystal": CardTemplate("#dff3ff", "#7cc4ea", "#0b3a66", "#0b2545", "crystals"),
    "red_classic": CardTemplate("#5c0a14", "#a3172b", "#ffd98a", "#fff7ec", "ornaments"),
    "midnight_fireworks": CardTemplate("#05060f", "#1b1240", "#ffcf5c", "#ffffff", "fireworks"),
    "candy_cane": CardTemplate("#fff6f6", "#ffe1e4", "#c8102e", "#3b0a12", "candy"),
    "northern_lights": CardTemplate("#020b16", "#0b2a3a", "#7dffcf", "#f0fffb", "aurora"),
}

CARD_W, CARD_H = 1080, 1350


def _motif(img: Image.Image, tpl: CardTemplate, seed: str) -> None:
    rnd = random.Random(seed)
    w, h = img.size
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    accent = hex_rgb(tpl.accent)
    if tpl.motif == "snowflakes":
        for _ in range(26):
            snowflake(d, rnd.uniform(0, w), rnd.uniform(0, h), rnd.uniform(12, 40), fill=(255, 255, 255, rnd.randint(70, 180)))
    elif tpl.motif == "gold_stars":
        for _ in range(60):
            r = rnd.uniform(4, 18)
            d.polygon(star_points(rnd.uniform(0, w), rnd.uniform(0, h), r, r * 0.42), fill=(*accent, rnd.randint(90, 230)))
    elif tpl.motif == "forest":
        for i in range(14):
            x = i * w / 13 + rnd.uniform(-30, 30)
            th = rnd.uniform(180, 320)
            base = h + 10
            d.polygon([(x, base - th), (x - th * 0.33, base), (x + th * 0.33, base)], fill=(6, 40 + i * 3, 28, 235))
        for _ in range(120):
            x, y, r = rnd.uniform(0, w), rnd.uniform(0, h), rnd.uniform(1, 3.5)
            d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, 200))
    elif tpl.motif == "crystals":
        for _ in range(18):
            snowflake(d, rnd.uniform(0, w), rnd.uniform(0, h), rnd.uniform(20, 60), fill=(255, 255, 255, 160), width=3)
    elif tpl.motif == "ornaments":
        for x in (90, 190, 290, w - 290, w - 190, w - 90):
            length = rnd.uniform(40, 150) if abs(x - w / 2) > 300 else 30
            d.line((x, 0, x, length), fill=(*accent, 220), width=3)
            r = rnd.uniform(26, 42)
            color = rnd.choice([(255, 215, 120), (255, 255, 255), (30, 120, 70)])
            d.ellipse((x - r, length, x + r, length + 2 * r), fill=(*color, 255))
            d.ellipse((x - r * 0.5, length + r * 0.3, x - r * 0.1, length + r * 0.7), fill=(255, 255, 255, 170))
    elif tpl.motif == "fireworks":
        for _ in range(6):
            cx, cy, r = rnd.uniform(100, w - 100), rnd.uniform(80, h * 0.55), rnd.uniform(70, 150)
            color = rnd.choice([(255, 207, 92), (255, 90, 160), (90, 200, 255), (140, 255, 170)])
            for k in range(24):
                a = math.radians(k * 15)
                d.line((cx + r * 0.25 * math.cos(a), cy + r * 0.25 * math.sin(a), cx + r * math.cos(a), cy + r * math.sin(a)), fill=(*color, 210), width=3)
                d.ellipse((cx + r * math.cos(a) - 4, cy + r * math.sin(a) - 4, cx + r * math.cos(a) + 4, cy + r * math.sin(a) + 4), fill=(*color, 255))
    elif tpl.motif == "candy":
        stripe = 40
        for k in range(-h // stripe, (w + h) // stripe):
            x = k * stripe * 2
            d.polygon([(x, 0), (x + stripe, 0), (x + stripe - 60, 60), (x - 60, 60)], fill=(200, 16, 46, 255))
            d.polygon([(x, h - 60), (x + stripe, h - 60), (x + stripe - 60, h), (x - 60, h)], fill=(200, 16, 46, 255))
    elif tpl.motif == "aurora":
        for band, color in enumerate([(60, 255, 180), (80, 160, 255), (180, 90, 255)]):
            pts = []
            for x in range(0, w + 40, 40):
                pts.append((x, 220 + band * 90 + math.sin(x / 140 + band) * 70))
            d.line(pts, fill=(*color, 150), width=70, joint="curve")
        layer = layer.filter(ImageFilter.GaussianBlur(28))
        d = ImageDraw.Draw(layer)
        for _ in range(90):
            x, y = rnd.uniform(0, w), rnd.uniform(0, h)
            d.point((x, y), fill=(255, 255, 255, 220))
    img.alpha_composite(layer)


def render_greeting_card(*, template: str, seed: str, headline: str, salutation: str, body: str, signature: str) -> bytes:
    tpl = CARD_TEMPLATES.get(template, CARD_TEMPLATES["snowy_night"])
    img = gradient((CARD_W, CARD_H), hex_rgb(tpl.bg_top), hex_rgb(tpl.bg_bottom)).convert("RGBA")
    _motif(img, tpl, seed)
    d = ImageDraw.Draw(img)
    accent, text_color = hex_rgb(tpl.accent), hex_rgb(tpl.text)

    # double frame
    d.rounded_rectangle((36, 36, CARD_W - 36, CARD_H - 36), radius=36, outline=(*accent, 255), width=5)
    d.rounded_rectangle((56, 56, CARD_W - 56, CARD_H - 56), radius=28, outline=(*accent, 120), width=2)

    if tpl.panel:  # translucent glass panel for readability
        panel = Image.new("RGBA", img.size, (0, 0, 0, 0))
        dark_text = sum(text_color) < 300
        fill = (255, 255, 255, 150) if dark_text else (5, 10, 25, 120)
        ImageDraw.Draw(panel).rounded_rectangle((110, 330, CARD_W - 110, CARD_H - 230), radius=40, fill=fill)
        img.alpha_composite(panel)
        d = ImageDraw.Draw(img)

    draw_centered(d, 110, "2027", font("serif_bold", 150), accent, CARD_W)
    draw_centered(d, 270, headline, font("serif_bold", 46), text_color, CARD_W)
    draw_centered(d, 380, salutation, font("serif_bold", 50), accent, CARD_W, shadow=False)

    lines, fnt, line_h = fit_text_block(d, body, "sans", CARD_W - 300, CARD_H - 230 - 480 - 40, start=44)
    block_h = len(lines) * line_h
    y = 470 + max(0, (CARD_H - 230 - 470 - 30 - block_h) // 2)
    for line in lines:
        draw_centered(d, y, line, fnt, text_color, CARD_W, shadow=False)
        y += line_h

    draw_centered(d, CARD_H - 205, signature, font("serif_bold", 38), accent, CARD_W)
    draw_centered(d, CARD_H - 120, "QORBOBO 2027", font("sans_bold", 26), text_color, CARD_W)
    return to_png(img)


# --------------------------------------------------------------------------- prediction cards
CATEGORY_COLORS: dict[str, tuple[str, str]] = {
    "love": ("#3a0a24", "#8a1f4f"),
    "money": ("#0c2416", "#1f6b3b"),
    "education": ("#0b1a3a", "#1f4c8a"),
    "career": ("#1a1406", "#5c4512"),
    "travel": ("#06263a", "#137a8a"),
    "luck": ("#1a0b33", "#4b2a8a"),
    "friendship": ("#2a1206", "#8a4a12"),
}


def render_prediction_card(*, category: str, category_label: str, text: str, disclaimer: str, seed: str) -> bytes:
    size = 1080
    top, bottom = CATEGORY_COLORS.get(category, ("#0b1530", "#23396e"))
    img = gradient((size, size), hex_rgb(top), hex_rgb(bottom)).convert("RGBA")
    snowfall(img, seed, count=120)
    glow(img, lambda g: g.ellipse((420, 90, 660, 330), fill=(255, 230, 160, 120)), radius=40)
    d = ImageDraw.Draw(img)
    d.polygon(star_points(540, 210, 80, 33), fill=GOLD)
    d.rounded_rectangle((40, 40, size - 40, size - 40), radius=40, outline=GOLD, width=4)
    draw_centered(d, 330, "✦ 2027 ✦", font("serif_bold", 60), GOLD, size)
    draw_centered(d, 410, category_label, font("sans_bold", 40), SNOW, size)
    lines, fnt, line_h = fit_text_block(d, text, "serif_bold", size - 220, 380, start=50)
    y = 500 + max(0, (380 - len(lines) * line_h) // 2)
    for line in lines:
        draw_centered(d, y, line, fnt, SNOW, size)
        y += line_h
    for i, line in enumerate(wrap_text(d, disclaimer, font("sans", 24), size - 200)[:2]):
        draw_centered(d, 925 + i * 32, line, font("sans", 24), (220, 225, 240), size, shadow=False)
    draw_centered(d, 990, "QORBOBO 2027", font("sans_bold", 24), GOLD, size, shadow=False)
    return to_png(img)


# --------------------------------------------------------------------------- gift cards
GIFT_COLORS: dict[str, tuple[RGB, RGB]] = {
    "mystery_box": ((88, 40, 160), (232, 193, 92)),
    "golden_star": ((180, 130, 30), (255, 255, 255)),
    "christmas_card": ((190, 25, 45), (232, 193, 92)),
    "friendship": ((20, 130, 90), (255, 220, 120)),
    "winter_surprise": ((40, 120, 210), (235, 245, 255)),
}


def render_gift_card(*, gift_type: str, title: str, message: str, sender_line: str, seed: str) -> bytes:
    size = 1080
    img = gradient((size, size), (8, 14, 36), (22, 40, 80)).convert("RGBA")
    snowfall(img, seed, count=140)
    box, ribbon = GIFT_COLORS.get(gift_type, GIFT_COLORS["mystery_box"])
    glow(img, lambda g: g.ellipse((300, 120, 780, 560), fill=(*ribbon, 70)), radius=60)
    d = ImageDraw.Draw(img)
    if gift_type == "golden_star":
        glow(img, lambda g: g.polygon(star_points(540, 340, 190, 80), fill=(*GOLD, 255)), radius=18)
    else:
        d.rounded_rectangle((370, 260, 710, 520), radius=18, fill=box)
        d.rounded_rectangle((345, 200, 735, 275), radius=14, fill=tuple(min(255, c + 25) for c in box))
        d.rectangle((520, 200, 560, 520), fill=ribbon)
        d.rectangle((370, 370, 710, 405), fill=ribbon)
        d.ellipse((440, 130, 540, 210), outline=ribbon, width=14)
        d.ellipse((540, 130, 640, 210), outline=ribbon, width=14)
    d = ImageDraw.Draw(img)
    draw_centered(d, 590, title, font("serif_bold", 54), GOLD, size)
    lines, fnt, line_h = fit_text_block(d, message or "✨", "sans", size - 220, 220, start=40)
    y = 680
    for line in lines:
        draw_centered(d, y, line, fnt, SNOW, size)
        y += line_h
    draw_centered(d, 940, sender_line, font("sans_bold", 34), (200, 220, 255), size)
    d.rounded_rectangle((40, 40, size - 40, size - 40), radius=40, outline=GOLD, width=4)
    return to_png(img)
