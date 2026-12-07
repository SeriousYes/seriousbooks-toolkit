"""Typographic covers with Pillow: KDP eBook cover (1600x2560) and paperback full wrap (300 DPI).

Optional cover art can come from a file or from the xAI images API (costs money; needs XAI_API_KEY).
Paperback sizes follow KDP's "Create a Paperback Cover" page (links in README).
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import textwrap
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, PngImagePlugin

from .config import Book, ConfigError

DPI = 300
BLEED = 0.125            # inches, top/bottom/outside
SPINE_PER_PAGE = {"white": 0.002252, "cream": 0.0025, "color": 0.002347, "standard_color": 0.002252}
SPINE_TEXT_MIN_PAGES = 79
MARGIN = 0.375           # inches from file edge for text (bleed + 0.25 safe)
BARCODE = (2.0, 1.2)     # inches, lower right of back cover, left blank

THEMES = {  # name: (top colour, bottom colour, text, accent)
    "midnight": ((14, 28, 56), (34, 64, 110), (245, 240, 225), (230, 190, 90)),
    "ember": ((50, 12, 10), (150, 50, 30), (255, 244, 230), (255, 190, 90)),
    "forest": ((12, 40, 30), (40, 90, 60), (240, 245, 230), (200, 220, 120)),
    "paper": ((240, 232, 214), (222, 208, 180), (40, 30, 24), (140, 50, 40)),
    "noir": ((8, 8, 10), (50, 50, 56), (240, 240, 240), (200, 60, 60)),
}
PALETTES = {
    **THEMES,
    "scifi": ((6, 14, 28), (4, 70, 88), (220, 245, 255), (40, 230, 210)),
    "ivory": ((248, 244, 236), (232, 224, 210), (28, 24, 20), (28, 24, 20)),
    "slate": ((36, 40, 48), (18, 20, 26), (244, 242, 236), (200, 196, 188)),
}
# Typographic presets for `cover generate` and the GUI Cover page. Themes above stay as palettes.
PRESETS = {
    "minimal": {"label": "Minimal", "palette": "ivory", "font": "libre-baskerville", "style": "minimal"},
    "bold": {"label": "Bold", "palette": "noir", "font": "merriweather", "style": "bold"},
    "classic": {"label": "Classic", "palette": "midnight", "font": "eb-garamond", "style": "classic"},
    "sci-fi": {"label": "Sci-fi", "palette": "scifi", "font": "source-sans-3", "style": "scifi"},
}
PRESET_ALIASES = {"scifi": "sci-fi", "sci_fi": "sci-fi", "science-fiction": "sci-fi", "sciencefiction": "sci-fi"}
EBOOK_SIZE = (1600, 2560)
EBOOK_RATIO = 2560 / 1600  # 1.6
AUDIOBOOK_SIZE = (3000, 3000)
_FONTS = {
    "serif": ["/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
              "/Library/Fonts/Georgia.ttf", "C:/Windows/Fonts/georgia.ttf"],
    "bold": ["/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
             "/Library/Fonts/Georgia Bold.ttf", "C:/Windows/Fonts/georgiab.ttf"],
}
_FACE_FILE = {"regular": "Regular", "italic": "Italic", "bold": "Bold", "bolditalic": "BoldItalic"}


def bundled_font_file(fid: str, face: str = "regular") -> Path | None:
    """Path to a bundled SIL OFL font face, or None."""
    from .typography import BUNDLED, bundled_dir
    if fid not in BUNDLED:
        return None
    name = _FACE_FILE.get(face.lower().replace("_", ""), face)
    p = bundled_dir(fid) / f"{name}.ttf"
    if p.is_file():
        return p
    fallback = bundled_dir(fid) / "Regular.ttf"
    return fallback if fallback.is_file() else None


def font(kind: str, size: int, font_id: str | None = None) -> ImageFont.FreeTypeFont:
    if font_id:
        p = bundled_font_file(font_id, "bold" if kind == "bold" else "regular")
        if p:
            return ImageFont.truetype(str(p), size)
    # Prefer a bundled serif so covers look the same on every machine, then system fonts.
    bundled = bundled_font_file("eb-garamond", "bold" if kind == "bold" else "regular")
    if bundled:
        return ImageFont.truetype(str(bundled), size)
    for p in _FONTS[kind]:
        if os.path.isfile(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def normalize_preset(name: str | None) -> str:
    key = (name or "classic").strip().lower().replace(" ", "-")
    key = PRESET_ALIASES.get(key, key)
    if key not in PRESETS:
        raise ConfigError(f"unknown cover preset {name!r}; choose from {', '.join(PRESETS)}")
    return key


def palette_of(name: str) -> tuple:
    if name not in PALETTES:
        raise ConfigError(f"unknown palette {name!r}; choose from {', '.join(PALETTES)}")
    return PALETTES[name]


# ---- geometry ---------------------------------------------------------
TRIMS = {"5x8": (5, 8), "5.25x8": (5.25, 8), "5.5x8.5": (5.5, 8.5), "6x9": (6, 9), "6.14x9.21": (6.14, 9.21),
         "7x10": (7, 10), "8x10": (8, 10), "8.5x11": (8.5, 11)}


def parse_trim(s: str) -> tuple[float, float]:
    try:
        w, h = str(s).lower().replace(" ", "").split("x")
        return float(w), float(h)
    except ValueError as e:
        raise ConfigError(f"trim must look like 6x9, got {s!r}") from e


def spine_width(pages: int, paper: str = "white") -> float:
    if paper not in SPINE_PER_PAGE:
        raise ConfigError(f"paper must be one of {', '.join(SPINE_PER_PAGE)}")
    return pages * SPINE_PER_PAGE[paper]


def wrap_size(trim: tuple[float, float], pages: int, paper: str = "white") -> dict:
    """Cover Width = Bleed + Back + Spine + Front + Bleed; Height = Bleed + Trim H + Bleed."""
    tw, th = trim
    sp = spine_width(pages, paper)
    return {"spine": sp, "width": BLEED + tw + sp + tw + BLEED, "height": BLEED + th + BLEED}


# ---- drawing helpers ---------------------------------------------------
def gradient(size, top, bottom) -> Image.Image:
    w, h = size
    col = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(h - 1, 1)
        col.putpixel((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    return col.resize((w, h))


def fit_text(draw, text, kind, max_w, start, min_size=20, font_id: str | None = None) -> tuple[ImageFont.FreeTypeFont, list[str]]:
    """Largest font (<= start) so the text wraps into at most 4 lines within max_w."""
    for size in range(start, min_size - 1, -4):
        f = font(kind, size, font_id)
        chars = max(4, int(max_w / (size * 0.58)))
        lines = textwrap.wrap(text, chars) or [text]
        if len(lines) <= 4 and all(draw.textlength(l, font=f) <= max_w for l in lines):
            return f, lines
    f = font(kind, min_size, font_id)
    return f, textwrap.wrap(text, max(4, int(max_w / (min_size * 0.58))))


def draw_lines(draw, lines, f, cx, y, fill, gap=1.25) -> int:
    for l in lines:
        w = draw.textlength(l, font=f)
        draw.text((cx - w / 2, y), l, font=f, fill=fill)
        y += int(f.size * gap)
    return y


def cover_art(size, art: Image.Image | None) -> Image.Image | None:
    if art is None:
        return None
    return fit_cover(art.convert("RGB"), size)


def fit_cover(im: Image.Image, size) -> Image.Image:
    """Scale and centre-crop to fill size."""
    w, h = size
    s = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


KDP_RATIO = EBOOK_RATIO  # 1.6
KDP_MAX_EDGE = 10000
KDP_MAX_WIDTH = 4000  # keep height = 1.6 * width under KDP's 10,000 px cap


def kdp_fit_size(width: int, height: int) -> tuple[int, int]:
    """Canvas size for a cover that is shorter than KDP's 1.6 ratio."""
    if width >= EBOOK_SIZE[0]:
        tw = min(int(width), KDP_MAX_WIDTH)
        th = int(round(tw * KDP_RATIO))
        if th > KDP_MAX_EDGE:
            tw = int(KDP_MAX_EDGE / KDP_RATIO)
            th = KDP_MAX_EDGE
        return tw, th
    return EBOOK_SIZE


def fit_cover_to_kdp(im: Image.Image, size: tuple[int, int] | None = None) -> Image.Image:
    """Place the art (fit to width, centered) on a taller KDP canvas with a blurred backdrop."""
    im = im.convert("RGB")
    tw, th = size or kdp_fit_size(im.width, im.height)
    bg = fit_cover(im, (tw, th))
    radius = max(16, min(tw, th) // 50)
    bg = bg.filter(ImageFilter.GaussianBlur(radius=radius))
    bg = ImageEnhance.Brightness(bg).enhance(0.75)
    fg_w, fg_h = tw, int(round(im.height * (tw / im.width)))
    fg = im.resize((fg_w, max(fg_h, 1)), Image.Resampling.LANCZOS if hasattr(Image, "Resampling") else Image.LANCZOS)
    if fg_h > th:
        top = (fg_h - th) // 2
        fg = fg.crop((0, top, tw, top + th))
        y = 0
    else:
        y = (th - fg_h) // 2
    bg.paste(fg, (0, y))
    return bg


def _unique_beside(path: Path) -> Path:
    if not path.exists():
        return path
    for i in range(2, 1000):
        alt = path.with_name(f"{path.stem}-{i}{path.suffix}")
        if not alt.exists():
            return alt
    raise ConfigError(f"could not find a free file name near {path.name}")


def fit_kdp_cover(book: Book, use: bool = False) -> dict:
    """Write a KDP-ratio JPEG beside the current cover. Never overwrites or deletes the original."""
    src = book.cover
    if not src or not Path(src).is_file():
        raise ConfigError("This book has no cover file to adjust. Add a cover on the Cover page first.")
    src = Path(src)
    with Image.open(src) as raw:
        src_im = raw.convert("RGB")
        tw, th = kdp_fit_size(src_im.width, src_im.height)
        out_im = fit_cover_to_kdp(src_im, (tw, th))
    dest = _unique_beside(src.parent / f"cover-kdp-{tw}x{th}.jpg")
    dest.parent.mkdir(parents=True, exist_ok=True)
    out_im.save(dest, "JPEG", quality=95, dpi=(72, 72))
    base = book.base.resolve()
    rel = dest.resolve().relative_to(base).as_posix()
    src_rel = src.resolve().relative_to(base).as_posix()
    used = False
    if use:
        set_cover_key(book, rel)
        used = True
    return {"ok": True, "rel": rel, "src": src_rel, "width": tw, "height": th, "used": used}


def _colors(theme: str, palette: tuple | None = None):
    return palette if palette is not None else palette_of(theme)


def render_front(book: Book, size, safe, theme="midnight", art: Image.Image | None = None, series: str = "",
                 style: str = "classic", font_id: str | None = None, palette: tuple | None = None) -> Image.Image:
    """Front panel. `safe` = (left, top, right, bottom) pixel insets that text must stay inside."""
    top, bottom, fg, accent = _colors(theme, palette)
    w, h = size
    im = gradient(size, top, bottom)
    a = cover_art(size, art)
    if a is not None:
        mask = Image.new("L", size)
        # With a photo or Grok background, fade the art so lettering stays readable.
        strength = 180 if art is not None else 235
        for y in range(h):
            mask.paste(int(strength * (y / h) ** 1.15), (0, y, w, y + 1))
        im = Image.composite(Image.new("RGB", size, top), a, mask)
        # A dark veil over the lower half so title and author stay crisp.
        veil = Image.new("RGBA", size, (0, 0, 0, 0))
        vd = ImageDraw.Draw(veil)
        vd.rectangle([0, int(h * 0.42), w, h], fill=(*top, 145))
        im = Image.alpha_composite(im.convert("RGBA"), veil).convert("RGB")
    d = ImageDraw.Draw(im)
    l, t, r, b = safe
    cx, tw = (l + w - r) // 2, w - l - r
    style = (style or "classic").lower()
    if style == "minimal":
        if series:
            f = font("serif", max(22, int(h * 0.018)), font_id)
            draw_lines(d, [series], f, cx, t + int(h * 0.08), accent)
        f, lines = fit_text(d, book.title, "bold", int(tw * 0.86), int(h * 0.055), font_id=font_id)
        y = t + int((h - t - b) * 0.36)
        y = draw_lines(d, lines, f, cx, y, fg, 1.15)
        d.line([(cx - tw // 10, y + 28), (cx + tw // 10, y + 28)], fill=accent, width=max(2, h // 900))
        y += 56
        if book.subtitle:
            f2, l2 = fit_text(d, book.subtitle, "serif", int(tw * 0.8), int(h * 0.026), font_id=font_id)
            y = draw_lines(d, l2, f2, cx, y, fg)
        f3, l3 = fit_text(d, book.author, "serif", int(tw * 0.8), int(h * 0.028), font_id=font_id)
        draw_lines(d, l3, f3, cx, h - b - int(f3.size * 1.5 * len(l3)), fg)
        return im
    if style == "bold":
        if series:
            f = font("bold", max(26, int(h * 0.022)), font_id)
            draw_lines(d, [series.upper()], f, l + tw // 2, t + int(h * 0.05), accent)
        f, lines = fit_text(d, book.title.upper(), "bold", tw, int(h * 0.12), min_size=36, font_id=font_id)
        y = t + int((h - t - b) * 0.22)
        y = draw_lines(d, lines, f, cx, y, fg, 1.05)
        d.rectangle([cx - tw // 5, y + 18, cx + tw // 5, y + 18 + max(8, h // 200)], fill=accent)
        y += 50
        if book.subtitle:
            f2, l2 = fit_text(d, book.subtitle.upper(), "bold", int(tw * 0.95), int(h * 0.032), font_id=font_id)
            y = draw_lines(d, l2, f2, cx, y, fg)
        f3, l3 = fit_text(d, book.author.upper(), "bold", int(tw * 0.95), int(h * 0.045), font_id=font_id)
        draw_lines(d, l3, f3, cx, h - b - int(f3.size * 1.4 * len(l3)), fg)
        return im
    if style == "scifi":
        # Geometric frame in the bleed-safe area.
        inset = max(8, h // 180)
        d.rectangle([l, t, w - r - 1, h - b - 1], outline=accent, width=inset)
        d.rectangle([l + inset * 3, t + inset * 3, w - r - 1 - inset * 3, h - b - 1 - inset * 3], outline=accent, width=max(1, inset // 2))
        if series:
            f = font("bold", max(22, int(h * 0.018)), font_id)
            draw_lines(d, [series.upper()], f, cx, t + int(h * 0.07), accent)
        f, lines = fit_text(d, book.title.upper(), "bold", int(tw * 0.9), int(h * 0.07), font_id=font_id)
        y = t + int((h - t - b) * 0.32)
        y = draw_lines(d, lines, f, cx, y, fg, 1.12)
        d.line([(l + int(tw * 0.15), y + 24), (w - r - int(tw * 0.15), y + 24)], fill=accent, width=max(2, h // 700))
        y += 50
        if book.subtitle:
            f2, l2 = fit_text(d, book.subtitle.upper(), "serif", int(tw * 0.85), int(h * 0.028), font_id=font_id)
            y = draw_lines(d, l2, f2, cx, y, accent)
        f3, l3 = fit_text(d, book.author.upper(), "bold", int(tw * 0.85), int(h * 0.032), font_id=font_id)
        draw_lines(d, l3, f3, cx, h - b - int(f3.size * 1.6 * len(l3)) - inset * 4, fg)
        return im
    # classic (default): centred serif title, rule, subtitle, author at the foot
    if series:
        f = font("serif", max(24, int(h * 0.02)), font_id)
        draw_lines(d, [series.upper()], f, cx, t + int(h * 0.02), accent)
    f, lines = fit_text(d, book.title.upper(), "bold", tw, int(h * 0.075), font_id=font_id)
    y = t + int((h - t - b) * 0.38)
    y = draw_lines(d, lines, f, cx, y, fg)
    d.line([(cx - tw // 6, y + 20), (cx + tw // 6, y + 20)], fill=accent, width=max(3, h // 600))
    y += 50
    if book.subtitle:
        f2, l2 = fit_text(d, book.subtitle, "serif", int(tw * 0.9), int(h * 0.035), font_id=font_id)
        y = draw_lines(d, l2, f2, cx, y, fg)
    f3, l3 = fit_text(d, book.author.upper(), "bold", int(tw * 0.9), int(h * 0.04), font_id=font_id)
    draw_lines(d, l3, f3, cx, h - b - int(f3.size * 1.4 * len(l3)), fg)
    return im


def render_back(book: Book, size, safe, theme, blurb: str, tagline: str, quotes: list[dict], bio: str,
                barcode_px=None, font_id: str | None = None, palette: tuple | None = None) -> Image.Image:
    top, bottom, fg, accent = _colors(theme, palette)
    w, h = size
    im = gradient(size, top, bottom)
    d = ImageDraw.Draw(im)
    l, t, r, b = safe
    tw = w - l - r
    y = t + int(h * 0.04)
    fs = max(22, int(h * 0.0145))
    if tagline:
        f, lines = fit_text(d, tagline, "bold", tw, int(h * 0.03), 24, font_id=font_id)
        y = draw_lines(d, lines, f, l + tw // 2, y, accent) + int(h * 0.02)
    for q in quotes[:3]:
        qf = font("serif", int(fs * 1.05), font_id)
        for ln in textwrap.wrap(f"\u201c{q['text']}\u201d", max(10, int(tw / (qf.size * 0.55)))):
            d.text((l, y), ln, font=qf, fill=fg)
            y += int(qf.size * 1.3)
        who = " ".join(x for x in (q.get("attribution"), f"({q['source']})" if q.get("source") else "") if x)
        if who:
            af = font("bold", int(fs * 0.85), font_id)
            d.text((l + tw // 6, y), "\u2014 " + who, font=af, fill=accent)
            y += int(af.size * 2)
    if blurb:
        bf = font("serif", fs, font_id)
        for para in blurb.strip().split("\n\n"):
            for ln in textwrap.wrap(" ".join(para.split()), max(10, int(tw / (fs * 0.55)))):
                d.text((l, y), ln, font=bf, fill=fg)
                y += int(fs * 1.4)
            y += int(fs * 0.7)
    if bio:
        bf = font("serif", int(fs * 0.85), font_id)
        y += int(fs)
        for ln in textwrap.wrap(" ".join(bio.split()), max(10, int(tw / (bf.size * 0.55)))):
            d.text((l, y), ln, font=bf, fill=fg)
            y += int(bf.size * 1.35)
    if barcode_px:  # left blank (white) so the ISBN barcode scans; KDP adds one if you leave it empty
        bw, bh = barcode_px
        d.rectangle([w - r - bw, h - b - bh, w - r, h - b], fill=(255, 255, 255))
    return im


def render_spine(book: Book, size, theme, font_id: str | None = None, palette: tuple | None = None) -> Image.Image:
    top, bottom, fg, accent = _colors(theme, palette)
    im = gradient(size, top, bottom)
    w, h = size
    pad = int(0.0625 * DPI) + 6
    txt_h = w - 2 * pad
    f = font("bold", max(10, int(txt_h * 0.5)), font_id)
    text = f"{book.title.upper()}   \u2022   {book.author.upper()}"
    maxlen = h - int(1.2 * DPI)
    while ImageDraw.Draw(im).textlength(text, font=f) > maxlen and f.size > 8:
        f = font("bold", f.size - 2, font_id)
    tl = Image.new("RGBA", (int(ImageDraw.Draw(im).textlength(text, font=f)) + 4, int(f.size * 1.4)), (0, 0, 0, 0))
    ImageDraw.Draw(tl).text((2, 0), text, font=f, fill=fg)
    tl = tl.rotate(-90, expand=True)
    im.paste(tl, ((w - tl.width) // 2, int(0.6 * DPI)), tl)
    return im


# ---- public entry points -------------------------------------------------
def quotes_of(book: Book) -> list[dict]:
    out = []
    for q in book.data.get("quotes") or []:
        if isinstance(q, str):
            out.append({"text": q})
        elif isinstance(q, dict) and q.get("text"):
            out.append({k: str(v) for k, v in q.items()})
        else:
            raise ConfigError("each quotes entry needs 'text'")
    return out


def make_ebook_cover(book: Book, out: Path, theme: str = "midnight", art: Image.Image | None = None,
                     style: str = "classic", font_id: str | None = None, palette: tuple | None = None) -> Path:
    if palette is None and theme not in PALETTES:
        raise ConfigError(f"unknown theme {theme!r}; choose from {', '.join(PALETTES)}")
    size = EBOOK_SIZE
    m = int(size[0] * 0.08)
    im = render_front(book, size, (m, int(m * 1.5), m, int(m * 1.5)), theme, art, str(book.data.get("series") or ""),
                      style, font_id, palette)
    return save_cover_image(im, Path(out), dpi=72)


GENERATED_MARK = b"seriousbooks-toolkit generated cover"


def is_generated_cover(path: Path) -> bool:
    """True for a cover this tool drew itself (title text is baked in, so it is not reusable as art)."""
    try:
        with Image.open(path) as im:
            raw = im.info.get("comment") or im.info.get("Comment") or b""
            if isinstance(raw, str):
                raw = raw.encode()
            return GENERATED_MARK in raw
    except Exception:  # noqa: BLE001
        return False


def default_art(book: Book) -> Path | None:
    """The book's own front cover file, when it is real artwork and not one of our generated covers."""
    c = book.cover
    return c if c and c.is_file() and not is_generated_cover(c) else None


def with_extension(path: Path, ext: str) -> Path:
    """Add `ext` when the path has no extension (cover -o wrap_art writes wrap_art.png)."""
    return path if path.suffix else path.with_name(path.name + ext)


def make_wrap_cover(book: Book, out_png: Path, pages: int, trim=None, paper="white", theme="midnight",
                    art: Image.Image | None = None, style: str = "classic", font_id: str | None = None,
                    palette: tuple | None = None) -> dict:
    if palette is None and theme not in PALETTES:
        raise ConfigError(f"unknown theme {theme!r}; choose from {', '.join(PALETTES)}")
    out_png = with_extension(Path(out_png), ".png")
    pr = book.data.get("print") or {}
    trim = trim or parse_trim(pr.get("trim") or "6x9")
    paper = paper or "white"
    g = wrap_size(trim, pages, paper)
    px = lambda inch: int(round(inch * DPI))  # noqa: E731
    W, H = px(g["width"]), px(g["height"])
    bl, tw, sw = px(BLEED), px(trim[0]), px(g["spine"])
    th = px(trim[1])
    margin = px(0.25 + 0.125)  # 0.25in safe margin inside the trim line
    wrap = Image.new("RGB", (W, H))
    # panels include bleed on their outer edges
    back_size = (bl + tw, H)
    front_size = (tw + bl, H)
    series = str(book.data.get("series") or "")
    colors = _colors(theme, palette)
    front = render_front(book, front_size, (int(0.25 * DPI), margin, margin, margin), theme, art, series,
                         style, font_id, palette)
    back = render_back(book, back_size, (margin, margin, int(0.25 * DPI), margin), theme,
                       str(book.data.get("blurb") or book.description or ""), str(book.data.get("tagline") or ""),
                       quotes_of(book), str(book.data.get("about_author") or "")[:600],
                       (px(BARCODE[0]), px(BARCODE[1])), font_id, palette)
    wrap.paste(back, (0, 0))
    wrap.paste(front, (bl + tw + sw, 0))
    spine_text = pages >= SPINE_TEXT_MIN_PAGES and sw > px(0.25)
    if sw > 0:
        spine_im = (render_spine(book, (sw, H), theme, font_id, palette) if spine_text
                    else gradient((sw, H), *colors[:2]))
        wrap.paste(spine_im, (bl + tw, 0))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    save_cover_image(wrap, out_png, dpi=DPI)
    pdf = out_png.with_suffix(".pdf")
    wrap.save(pdf, "PDF", resolution=DPI)
    guides = wrap_guides(trim, pages, paper)
    return {"png": out_png, "pdf": pdf, "spine_in": g["spine"], "width_in": g["width"], "height_in": g["height"],
            "spine_text": spine_text, "guides": guides, "pages": pages, "trim": f"{trim[0]}x{trim[1]}", "paper": paper}


# ---- xAI image generation (optional, paid) ---------------------------------
# Current docs: https://docs.x.ai/docs/guides/image-generation
# POST https://api.x.ai/v1/images/generations  model grok-imagine-image-2.0
IMAGE_URL = os.environ.get("XAI_IMAGE_URL") or "https://api.x.ai/v1/images/generations"
IMAGE_MODEL = os.environ.get("XAI_IMAGE_MODEL") or "grok-imagine-image-2.0"
IMAGE_DOCS = "https://docs.x.ai/docs/guides/image-generation"
NO_KEY_MSG = ("XAI_API_KEY is not set, so Grok cover art is skipped.\n"
              "Get a key at https://console.x.ai and set the XAI_API_KEY environment variable. "
              "Image generation is billed by xAI. The typographic templates work without a key.")


def _urlopen(req, timeout=120, retries=1):
    """Hook that tests can patch. Uses the shared opener (timeout, one retry, no auto-proxy)."""
    from .grok import open_url
    return open_url(req, timeout=timeout, retries=retries)


def has_xai_key() -> bool:
    return bool(os.environ.get("XAI_API_KEY", "").strip())


def art_prompt(book: Book) -> str:
    desc = book.description or book.subtitle or book.title
    genre = ", ".join(str(s) for s in (book.subjects or [])[:4])
    genre_bit = f" Genre: {genre}." if genre else ""
    return (f"Book cover artwork, portrait orientation, no text, no lettering, no titles, no logos, no typography. "
            f"Atmospheric, evocative, painterly illustration for the novel \"{book.title}\".{genre_bit} Story: {desc[:900]}")


def _image_from_item(item: dict) -> Image.Image:
    import io
    if item.get("b64_json"):
        raw = base64.b64decode(item["b64_json"])
    elif item.get("url"):
        with _urlopen(urllib.request.Request(item["url"])) as r2:
            raw = r2.read()
    else:
        raise ConfigError("xAI image response had no b64_json or url")
    return Image.open(io.BytesIO(raw)).convert("RGB")


def generate_arts(book: Book, prompt: str | None = None, model: str | None = None, n: int = 1,
                  aspect_ratio: str = "2:3") -> list[Image.Image]:
    """Call the xAI image API. n is 1–10. Never call this unless XAI_API_KEY is set."""
    key = os.environ.get("XAI_API_KEY", "").strip()
    if not key:
        raise ConfigError(NO_KEY_MSG)
    n = max(1, min(int(n or 1), 10))
    body = {
        "model": model or IMAGE_MODEL,
        "prompt": prompt or art_prompt(book),
        "n": n,
        "response_format": "b64_json",
        "aspect_ratio": aspect_ratio,
        "resolution": "2k",
    }
    req = urllib.request.Request(IMAGE_URL, data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    from .grok import explain_error, safe_print
    from . import diaglog
    import time as _time
    safe_print(f"Asking Grok for {n} cover image{'s' if n != 1 else ''} (this is billed by xAI)...")
    status = None
    t0 = _time.monotonic()
    try:
        try:
            with _urlopen(req, timeout=120) as r:
                status = getattr(r, "status", None) or getattr(r, "code", None) or 200
                payload = json.load(r)
            items = payload["data"]
            return [_image_from_item(item) for item in items[:n]]
        except urllib.error.HTTPError as e:
            status = e.code
            detail = e.read().decode(errors="replace")[:300]
            raise ConfigError(f"{explain_error(e)} {detail}".strip()) from e
        except (urllib.error.URLError, TimeoutError, OSError, KeyError, IndexError, ValueError) as e:
            raise ConfigError(explain_error(e)) from e
    finally:
        try:
            diaglog.grok_call(model=body["model"], task="cover-art",
                              duration=_time.monotonic() - t0, http_status=status)
        except Exception:
            pass


def generate_art(book: Book, prompt: str | None = None, model: str | None = None) -> Image.Image:
    """One image; kept for the existing `cover --grok-art` command and tests."""
    return generate_arts(book, prompt, model, n=1)[0]


def save_cover_image(im: Image.Image, out: Path, dpi: int = 72) -> Path:
    """Save a cover, marking it as toolkit-generated so later wraps do not reuse it as art."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    ext = out.suffix.lower() or ".png"
    if ext in (".jpg", ".jpeg"):
        im.convert("RGB").save(out, "JPEG", quality=95, dpi=(dpi, dpi), comment=GENERATED_MARK)
    else:
        meta = PngImagePlugin.PngInfo()
        meta.add_text("Comment", GENERATED_MARK.decode())
        im.save(out, "PNG", dpi=(dpi, dpi), pnginfo=meta)
    return out


def wrap_guides(trim, pages: int, paper: str = "white") -> dict:
    """Pixel guides for the paperback wrap: bleed, trim, spine and the barcode box."""
    tw, th = trim if not isinstance(trim, str) else parse_trim(trim)
    g = wrap_size((tw, th), pages, paper)
    def px(inch):
        return int(round(inch * DPI))
    W, H = px(g["width"]), px(g["height"])
    bl, front_w, sw = px(BLEED), px(tw), px(g["spine"])
    front_h = px(th)
    barcode_w, barcode_h = px(BARCODE[0]), px(BARCODE[1])
    margin = px(0.25 + 0.125)
    return {
        "dpi": DPI,
        "width_px": W,
        "height_px": H,
        "width_in": g["width"],
        "height_in": g["height"],
        "spine_in": g["spine"],
        "bleed_px": bl,
        "bleed": {"x": 0, "y": 0, "w": W, "h": H, "inset": bl},
        "back_trim": {"x": bl, "y": bl, "w": front_w, "h": front_h},
        "spine": {"x": bl + front_w, "y": 0, "w": sw, "h": H},
        "front_trim": {"x": bl + front_w + sw, "y": bl, "w": front_w, "h": front_h},
        "barcode": {"x": bl + front_w - margin - barcode_w, "y": H - bl - margin - barcode_h,
                    "w": barcode_w, "h": barcode_h},
        "pages": pages,
        "trim": f"{tw}x{th}",
        "paper": paper,
    }


def make_audiobook_cover(book: Book, out: Path, theme: str = "midnight", art: Image.Image | None = None,
                         style: str = "classic", font_id: str | None = None, palette: tuple | None = None) -> Path:
    """3000x3000 square, a common audiobook / ACX size (minimum is 2400x2400)."""
    size = AUDIOBOOK_SIZE
    m = int(size[0] * 0.1)
    im = render_front(book, size, (m, m, m, m), theme, art, str(book.data.get("series") or ""),
                      style, font_id, palette)
    return save_cover_image(im, Path(out), dpi=72)


# ---- inventory, KDP pills, generate, use -----------------------------------
def image_metrics(path: Path) -> dict:
    path = Path(path)
    with Image.open(path) as im:
        w, h = im.size
        dpi = im.info.get("dpi") or im.info.get("jfif_density") or (0, 0)
        if isinstance(dpi, (int, float)):
            dpi_x = dpi_y = float(dpi)
        else:
            dpi_x, dpi_y = float(dpi[0] or 0), float(dpi[1] or dpi[0] or 0)
        if dpi_x > 20 and dpi_x < 40:  # some JPEGs store JFIF density as pixels/cm (28.35 ≈ 72 dpi)
            dpi_x, dpi_y = dpi_x * 2.54, dpi_y * 2.54
        ratio = (h / w) if w else 0
        return {"path": str(path), "width": w, "height": h, "dpi": round(dpi_x, 1) if dpi_x else 0,
                "dpi_y": round(dpi_y, 1) if dpi_y else 0, "ratio": round(ratio, 3) if ratio else 0,
                "format": im.format or path.suffix.lstrip(".").upper(), "mode": im.mode,
                "bytes": path.stat().st_size}


def ratio_label(ratio: float) -> str:
    if not ratio:
        return "?"
    return f"1:{ratio:.2f}".replace("1:1.60", "1:1.6")


def _pill(level: str, reason: str) -> dict:
    return {"level": level, "reason": reason}


def kdp_pill(path: Path, kind: str = "ebook", expected: dict | None = None) -> dict:
    """A short ok/warn/error pill in plain words. Reuses kdp.check_cover for ebook fronts."""
    from . import kdp
    path = Path(path)
    try:
        m = image_metrics(path)
    except Exception as e:  # noqa: BLE001
        return {**_pill("error", f"Could not read this image ({e})."), "width": 0, "height": 0, "dpi": 0, "ratio": 0}
    w, h, dpi, ratio = m["width"], m["height"], m["dpi"], m["ratio"]
    findings = []
    if kind == "ebook":
        findings = kdp.check_cover(path.read_bytes(), path.stat().st_size)
        if w == EBOOK_SIZE[0] and h == EBOOK_SIZE[1]:
            reason = f"Ebook cover is the recommended {EBOOK_SIZE[0]}x{EBOOK_SIZE[1]} pixels (1:1.6)."
            errors = [f for f in findings if f.level == "error"]
            warns = [f for f in findings if f.level == "warn" and "PNG" not in f.msg]
            if errors:
                level, reason = "error", errors[0].msg
            elif warns:
                level, reason = "warn", warns[0].msg
            elif any("PNG" in f.msg for f in findings):
                level, reason = "ok", reason + " (PNG preview; KDP prefers JPEG — Use this cover saves one.)"
            else:
                level = "ok"
        elif w and h:
            level = "error" if (h < 1000 or w < 625) else "warn"
            reason = (f"Ebook cover should be {EBOOK_SIZE[0]}x{EBOOK_SIZE[1]} (1:1.6); "
                      f"yours is {w}x{h}" + (f" ({ratio_label(ratio)})" if ratio else "") + ".")
        else:
            level, reason = "error", "Could not read the cover's width and height."
    elif kind == "wrap":
        exp = expected or {}
        ew, eh = int(exp.get("width_px") or 0), int(exp.get("height_px") or 0)
        if ew and eh and (w, h) != (ew, eh):
            level, reason = "warn", (f"Paperback wrap for this trim and page count should be {ew}x{eh} px at 300 DPI; "
                                     f"yours is {w}x{h}. Click Rebuild wrap if the page count changed.")
        elif dpi and abs(dpi - DPI) > 5:
            level, reason = "warn", f"Paperback wrap should be 300 DPI; yours is {dpi:.0f} DPI."
        elif m["mode"] not in ("RGB", "RGBA"):
            level, reason = "warn", f"Wrap is {m['mode']}; KDP's cover tool works best with RGB."
        else:
            level, reason = "ok", f"Paperback wrap is {w}x{h} px at {dpi or DPI:.0f} DPI, with bleed and a barcode-safe box."
    elif kind == "audiobook":
        if w != h:
            level, reason = "warn", f"Audiobook cover should be square; yours is {w}x{h}."
        elif w < 2400 or h < 2400:
            level, reason = "warn", f"Audiobook (ACX) covers should be at least 2400x2400 pixels; yours is {w}x{h}."
        elif (w, h) == AUDIOBOOK_SIZE:
            level, reason = "ok", "Audiobook square is 3000x3000 pixels (above the 2400x2400 ACX minimum)."
        else:
            level, reason = "ok", f"Audiobook square is {w}x{h} pixels (ACX minimum is 2400x2400)."
    else:
        if expected and expected.get("width") and (w, h) != (expected["width"], expected.get("height", h)):
            level, reason = "warn", (f"This graphic is usually {expected['width']}x{expected['height']} px; "
                                     f"yours is {w}x{h}.")
        else:
            level, reason = "ok", f"{w}x{h} px" + (f" at {dpi:.0f} DPI" if dpi else "") + "."
    return {**m, **_pill(level, reason)}


def resolve_pages(book: Book, pages: int | None = None) -> tuple[int, str]:
    if pages:
        return int(pages), "entered"
    pr = book.data.get("print") or {}
    if pr.get("pages"):
        return int(pr["pages"]), "book.yaml"
    from .versioning import get_state
    stored = (get_state(book) or {}).get("print_pages")
    if stored:
        return int(stored), "last print PDF"
    return 200, "estimate (build the print PDF for an accurate spine)"


def describe_asset(path: Path, kind: str, label: str, expected: dict | None = None, book_base: Path | None = None) -> dict:
    rel = path.name
    if book_base:
        try:
            rel = path.resolve().relative_to(book_base.resolve()).as_posix()
        except ValueError:
            rel = path.name
    info = kdp_pill(path, kind, expected)
    info.update({"kind": kind, "label": label, "rel": rel, "exists": path.is_file()})
    return info


def list_cover_assets(book: Book) -> list[dict]:
    """Current ebook front, paperback wrap, audiobook square, and any launch graphics."""
    from .social import SIZES
    base = book.base
    cover_dir = base / "cover"
    out = []
    ebook = book.cover if book.cover and book.cover.is_file() else None
    if ebook is None:
        for name in ("cover.jpg", "cover.jpeg", "cover.png"):
            cand = cover_dir / name
            if cand.is_file():
                ebook = cand
                break
    if ebook:
        out.append(describe_asset(ebook, "ebook", "Ebook front cover", None, base))
    pages, _src = resolve_pages(book)
    pr = book.data.get("print") or {}
    trim = parse_trim(pr.get("trim") or "6x9")
    paper = pr.get("paper") or "white"
    guides = wrap_guides(trim, pages, paper)
    wrap = cover_dir / "wrap.png"
    if wrap.is_file():
        out.append(describe_asset(wrap, "wrap", "Paperback wrap (back, spine, front)", guides, base))
        out[-1]["guides"] = guides
    for name, label in (("audiobook.png", "Audiobook square"), ("audiobook.jpg", "Audiobook square"),
                        ("square.png", "Audiobook square")):
        p = cover_dir / name
        if p.is_file():
            out.append(describe_asset(p, "audiobook", label, None, base))
            break
    social_dir = base / "output" / "social"
    if social_dir.is_dir():
        for p in sorted(social_dir.glob("*.png")):
            kind_key = next((k for k in SIZES if k in p.stem), None)
            expected = {"width": SIZES[kind_key][0], "height": SIZES[kind_key][1]} if kind_key else None
            label = "Social: " + p.stem.replace("_", " ")
            out.append(describe_asset(p, "social", label, expected, base))
    # Other loose files in cover/ (generated versions, extras) as thumbnails, skipping ones already listed
    seen = {Path(a["path"]).resolve() for a in out}
    if cover_dir.is_dir():
        for p in sorted(cover_dir.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
                continue
            if p.resolve() in seen or p.name.startswith("."):
                continue
            if "generated" in p.parts:
                continue  # listed separately as versions
            out.append(describe_asset(p, "other", p.name, None, base))
            seen.add(p.resolve())
    return out


def list_generated(book: Book, limit: int = 24) -> list[dict]:
    folder = book.base / "cover" / "generated"
    if not folder.is_dir():
        return []
    files = sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg"}),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    out = []
    for p in files[:limit]:
        kind = "audiobook" if "audiobook" in p.stem else "wrap" if "wrap" in p.stem else "ebook"
        out.append(describe_asset(p, kind, p.name, None, book.base))
    return out


def _set_yaml_key(cfg: Path, key: str, value: str) -> None:
    """Replace or append a simple top-level `key: value` line, keeping the rest of the file."""
    text = cfg.read_text(encoding="utf-8")
    pattern = re.compile(rf"^{re.escape(key)}:\s*.*$", re.M)
    line = f"{key}: {value}"
    if pattern.search(text):
        cfg.write_text(pattern.sub(line, text, count=1), encoding="utf-8")
    else:
        cfg.write_text(text.rstrip() + "\n" + line + "\n", encoding="utf-8")


def set_cover_key(book: Book, rel: str) -> None:
    from .config import find_config
    cfg = find_config(book.base)
    if not cfg or cfg.suffix == ".toml":
        raise ConfigError("the cover path can only be updated in a YAML book.yaml")
    _set_yaml_key(cfg, "cover", rel)


def apply_ai_cover_disclosure(book: Book) -> None:
    """Add cover_art (and the Grok tool name) to ai_disclosure without removing existing answers."""
    import yaml
    from .config import find_config
    cfg = find_config(book.base)
    if not cfg or cfg.suffix == ".toml":
        return
    data = yaml.safe_load(cfg.read_text(encoding="utf-8")) or {}
    d = dict(data.get("ai_disclosure") or {})
    uses = [str(u) for u in (d.get("uses") or [])]
    if "cover_art" not in uses:
        uses.append("cover_art")
    d["uses"] = uses
    tools = [str(t) for t in (d.get("tools") or [])]
    if "Grok (xAI)" not in tools:
        tools.append("Grok (xAI)")
    d["tools"] = tools
    data["ai_disclosure"] = d
    bak = cfg.with_name(cfg.name + ".bak")
    if not bak.exists():
        bak.write_bytes(cfg.read_bytes())
    cfg.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")


def import_cover(book: Book, src: str | Path) -> dict:
    """Copy an image into cover/ and point book.yaml at it. The previous cover file is left alone."""
    src = Path(src).expanduser().resolve()
    if not src.is_file():
        raise ConfigError(f"image not found: {src}")
    if src.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
        raise ConfigError("cover must be a .jpg, .jpeg or .png file")
    dest_dir = book.base / "cover"
    dest_dir.mkdir(parents=True, exist_ok=True)
    try:
        already = src.resolve().is_relative_to(dest_dir.resolve())  # py3.9+: use try
    except AttributeError:
        try:
            src.resolve().relative_to(dest_dir.resolve())
            already = True
        except ValueError:
            already = False
    if already:
        dest = src
    else:
        dest = dest_dir / src.name
        if dest.exists() and dest.resolve() != src:
            dest = dest_dir / f"{src.stem}-{_stamp()}{src.suffix.lower()}"
        if dest.resolve() != src:
            shutil.copy2(src, dest)
    rel = dest.resolve().relative_to(book.base.resolve()).as_posix()
    set_cover_key(book, rel)
    return {"rel": rel, "path": str(dest)}


def use_generated_cover(book: Book, src: str | Path, mark_ai: bool = False) -> dict:
    """Make a generated (or chosen) file the book cover without deleting the previous one."""
    src = Path(src)
    if not src.is_file():
        raise ConfigError(f"image not found: {src}")
    # Keep a JPEG in cover/ for KDP; leave the generated original where it is.
    dest = book.base / "cover" / f"cover-{_stamp()}{src.suffix.lower()}"
    if src.suffix.lower() in {".png"}:
        dest = book.base / "cover" / f"cover-{_stamp()}.jpg"
        with Image.open(src) as im:
            im.convert("RGB").save(dest, "JPEG", quality=95, dpi=(72, 72))
    else:
        shutil.copy2(src, dest)
    rel = dest.resolve().relative_to(book.base.resolve()).as_posix()
    set_cover_key(book, rel)
    if mark_ai:
        apply_ai_cover_disclosure(book)
    return {"rel": rel, "path": str(dest)}


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def open_cover_folder(book: Book) -> dict:
    import subprocess
    import sys
    folder = book.base / "cover"
    folder.mkdir(parents=True, exist_ok=True)
    try:
        if sys.platform == "win32":
            os.startfile(folder)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.run(["open", str(folder)], check=False, timeout=10)
        else:
            subprocess.run(["xdg-open", str(folder)], check=False, timeout=10)
        opened = True
    except Exception:  # noqa: BLE001
        opened = False
    return {"path": str(folder), "opened": opened}


def cover_options() -> dict:
    from .typography import BUNDLED
    return {
        "presets": {k: v["label"] for k, v in PRESETS.items()},
        "palettes": list(PALETTES),
        "fonts": {k: v["name"] for k, v in BUNDLED.items()},
        "image_url": IMAGE_URL,
        "image_model": IMAGE_MODEL,
        "image_docs": IMAGE_DOCS,
        "has_key": has_xai_key(),
    }


def cover_state(book: Book) -> dict:
    pages, pages_src = resolve_pages(book)
    pr = book.data.get("print") or {}
    trim = pr.get("trim") or "6x9"
    paper = pr.get("paper") or "white"
    guides = wrap_guides(parse_trim(trim), pages, paper)
    current = None
    if book.cover and book.cover.is_file():
        current = describe_asset(book.cover, "ebook", "Ebook front cover", None, book.base)
    assets = list_cover_assets(book)
    wrap = next((a for a in assets if a["kind"] == "wrap"), None)
    return {
        **cover_options(),
        "title": book.title,
        "author": book.author,
        "subtitle": book.subtitle,
        "series": str(book.data.get("series") or ""),
        "pages": pages,
        "pages_src": pages_src,
        "trim": trim,
        "paper": paper,
        "guides": guides,
        "current": current,
        "assets": assets,
        "wrap": wrap,
        "generated": list_generated(book),
        "prompt": art_prompt(book),
        "cover_folder": str(book.base / "cover"),
        "ai_disclosure_note": (
            "KDP asks you to disclose AI-generated cover art when you publish. "
            "If you use a Grok image, the toolkit will add cover_art to this book's ai_disclosure. "
            "You still answer KDP's questions yourself."
        ),
    }


def generate_covers(book: Book, *, mode: str = "template", preset: str = "classic", palette: str | None = None,
                    font_id: str | None = None, art_path: str | Path | None = None, prompt: str | None = None,
                    count: int = 1, pages: int | None = None, paper: str | None = None,
                    model: str | None = None, use: bool = False) -> dict:
    """Render typographic covers, or Grok art with typographic lettering overlaid.

    Files go in cover/generated/<timestamp>-....png. The current cover file is not deleted.
    """
    preset = normalize_preset(preset)
    spec = PRESETS[preset]
    pal_name = palette or spec["palette"]
    colors = palette_of(pal_name)
    font_id = font_id or spec["font"]
    style = spec["style"]
    page_count, pages_src = resolve_pages(book, pages)
    paper = paper or (book.data.get("print") or {}).get("paper") or "white"
    mode = (mode or "template").lower()
    if mode not in {"template", "grok"}:
        raise ConfigError("mode must be template or grok")

    arts: list[Image.Image | None]
    if mode == "grok":
        n = max(2, min(int(count or 3), 4)) if count in (None, 0) else max(1, min(int(count), 10))
        arts = generate_arts(book, prompt=prompt, model=model, n=n)
    elif art_path:
        p = Path(art_path).expanduser()
        if not p.is_file():
            raise ConfigError(f"background image not found: {p}")
        arts = [Image.open(p).convert("RGB")]
    else:
        arts = [None]

    stamp = _stamp()
    out_dir = book.base / "cover" / "generated"
    out_dir.mkdir(parents=True, exist_ok=True)
    options = []
    from .grok import safe_print as _say
    for i, art in enumerate(arts, 1):
        _say(f"Rendering cover option {i} of {len(arts)}...")
        stem = f"{stamp}-{mode}-{preset}-{i}"
        ebook = out_dir / f"{stem}-ebook.png"
        wrap_png = out_dir / f"{stem}-wrap.png"
        audio = out_dir / f"{stem}-audiobook.png"
        make_ebook_cover(book, ebook, pal_name, art, style, font_id, colors)
        wrap = make_wrap_cover(book, wrap_png, page_count, None, paper, pal_name, art, style, font_id, colors)
        make_audiobook_cover(book, audio, pal_name, art, style, font_id, colors)
        options.append({
            "id": stem,
            "ebook": describe_asset(ebook, "ebook", "Ebook front cover", None, book.base),
            "wrap": {**describe_asset(wrap_png, "wrap", "Paperback wrap", wrap.get("guides"), book.base),
                     "guides": wrap.get("guides"), "pdf": wrap["pdf"].relative_to(book.base).as_posix()},
            "audiobook": describe_asset(audio, "audiobook", "Audiobook square", None, book.base),
        })
    used = None
    if use and options:
        used = use_generated_cover(book, book.base / options[0]["ebook"]["rel"], mark_ai=(mode == "grok"))
    return {
        "mode": mode,
        "preset": preset,
        "palette": pal_name,
        "font": font_id,
        "pages": page_count,
        "pages_src": pages_src,
        "options": options,
        "used": used,
        "ai_disclosure": mode == "grok",
        "model": (model or IMAGE_MODEL) if mode == "grok" else None,
    }
