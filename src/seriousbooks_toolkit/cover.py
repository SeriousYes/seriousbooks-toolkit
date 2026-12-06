"""Typographic covers with Pillow: KDP eBook cover (1600x2560) and paperback full wrap (300 DPI).

Optional cover art can come from a file or from the xAI images API (costs money; needs XAI_API_KEY).
Paperback sizes follow KDP's "Create a Paperback Cover" page (links in README).
"""
from __future__ import annotations

import base64
import json
import os
import textwrap
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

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
_FONTS = {
    "serif": ["/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
              "/Library/Fonts/Georgia.ttf", "C:/Windows/Fonts/georgia.ttf"],
    "bold": ["/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
             "/Library/Fonts/Georgia Bold.ttf", "C:/Windows/Fonts/georgiab.ttf"],
}


def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    for p in _FONTS[kind]:
        if os.path.isfile(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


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


def fit_text(draw, text, kind, max_w, start, min_size=20) -> tuple[ImageFont.FreeTypeFont, list[str]]:
    """Largest font (<= start) so the text wraps into at most 4 lines within max_w."""
    for size in range(start, min_size - 1, -4):
        f = font(kind, size)
        chars = max(4, int(max_w / (size * 0.58)))
        lines = textwrap.wrap(text, chars) or [text]
        if len(lines) <= 4 and all(draw.textlength(l, font=f) <= max_w for l in lines):
            return f, lines
    f = font(kind, min_size)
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


def render_front(book: Book, size, safe, theme="midnight", art: Image.Image | None = None, series: str = "") -> Image.Image:
    """Front panel. `safe` = (left, top, right, bottom) pixel insets that text must stay inside."""
    top, bottom, fg, accent = THEMES[theme]
    w, h = size
    im = gradient(size, top, bottom)
    a = cover_art(size, art)
    if a is not None:
        mask = Image.new("L", size)
        for y in range(h):
            mask.paste(int(235 * (y / h) ** 1.4), (0, y, w, y + 1))
        im = Image.composite(Image.new("RGB", size, top), a, mask)
    d = ImageDraw.Draw(im)
    l, t, r, b = safe
    cx, tw = (l + w - r) // 2, w - l - r
    if series:
        f = font("serif", max(24, int(h * 0.02)))
        draw_lines(d, [series.upper()], f, cx, t + int(h * 0.02), accent)
    f, lines = fit_text(d, book.title.upper(), "bold", tw, int(h * 0.075))
    y = t + int((h - t - b) * 0.38)
    y = draw_lines(d, lines, f, cx, y, fg)
    d.line([(cx - tw // 6, y + 20), (cx + tw // 6, y + 20)], fill=accent, width=max(3, h // 600))
    y += 50
    if book.subtitle:
        f2, l2 = fit_text(d, book.subtitle, "serif", int(tw * 0.9), int(h * 0.035))
        y = draw_lines(d, l2, f2, cx, y, fg)
    f3, l3 = fit_text(d, book.author.upper(), "bold", int(tw * 0.9), int(h * 0.04))
    draw_lines(d, l3, f3, cx, h - b - int(f3.size * 1.4 * len(l3)), fg)
    return im


def render_back(book: Book, size, safe, theme, blurb: str, tagline: str, quotes: list[dict], bio: str,
                barcode_px=None) -> Image.Image:
    top, bottom, fg, accent = THEMES[theme]
    w, h = size
    im = gradient(size, top, bottom)
    d = ImageDraw.Draw(im)
    l, t, r, b = safe
    tw = w - l - r
    y = t + int(h * 0.04)
    fs = max(22, int(h * 0.0145))
    if tagline:
        f, lines = fit_text(d, tagline, "bold", tw, int(h * 0.03), 24)
        y = draw_lines(d, lines, f, l + tw // 2, y, accent) + int(h * 0.02)
    for q in quotes[:3]:
        qf = font("serif", int(fs * 1.05))
        for ln in textwrap.wrap(f"\u201c{q['text']}\u201d", max(10, int(tw / (qf.size * 0.55)))):
            d.text((l, y), ln, font=qf, fill=fg)
            y += int(qf.size * 1.3)
        who = " ".join(x for x in (q.get("attribution"), f"({q['source']})" if q.get("source") else "") if x)
        if who:
            af = font("bold", int(fs * 0.85))
            d.text((l + tw // 6, y), "\u2014 " + who, font=af, fill=accent)
            y += int(af.size * 2)
    if blurb:
        bf = font("serif", fs)
        for para in blurb.strip().split("\n\n"):
            for ln in textwrap.wrap(" ".join(para.split()), max(10, int(tw / (fs * 0.55)))):
                d.text((l, y), ln, font=bf, fill=fg)
                y += int(fs * 1.4)
            y += int(fs * 0.7)
    if bio:
        bf = font("serif", int(fs * 0.85))
        y += int(fs)
        for ln in textwrap.wrap(" ".join(bio.split()), max(10, int(tw / (bf.size * 0.55)))):
            d.text((l, y), ln, font=bf, fill=fg)
            y += int(bf.size * 1.35)
    if barcode_px:  # left blank (white) so the ISBN barcode scans; KDP adds one if you leave it empty
        bw, bh = barcode_px
        d.rectangle([w - r - bw, h - b - bh, w - r, h - b], fill=(255, 255, 255))
    return im


def render_spine(book: Book, size, theme) -> Image.Image:
    top, bottom, fg, accent = THEMES[theme]
    im = gradient(size, top, bottom)
    w, h = size
    pad = int(0.0625 * DPI) + 6
    txt_h = w - 2 * pad
    f = font("bold", max(10, int(txt_h * 0.5)))
    text = f"{book.title.upper()}   \u2022   {book.author.upper()}"
    maxlen = h - int(1.2 * DPI)
    while ImageDraw.Draw(im).textlength(text, font=f) > maxlen and f.size > 8:
        f = font("bold", f.size - 2)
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


def make_ebook_cover(book: Book, out: Path, theme: str = "midnight", art: Image.Image | None = None) -> Path:
    if theme not in THEMES:
        raise ConfigError(f"unknown theme {theme!r}; choose from {', '.join(THEMES)}")
    size = (1600, 2560)
    m = int(size[0] * 0.08)
    im = render_front(book, size, (m, int(m * 1.5), m, int(m * 1.5)), theme, art, str(book.data.get("series") or ""))
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=95, dpi=(72, 72), comment=GENERATED_MARK)
    return out


GENERATED_MARK = b"seriousbooks-toolkit generated cover"


def is_generated_cover(path: Path) -> bool:
    """True for a cover this tool drew itself (title text is baked in, so it is not reusable as art)."""
    try:
        with Image.open(path) as im:
            return GENERATED_MARK in (im.info.get("comment") or b"")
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
                    art: Image.Image | None = None) -> dict:
    if theme not in THEMES:
        raise ConfigError(f"unknown theme {theme!r}; choose from {', '.join(THEMES)}")
    out_png = with_extension(Path(out_png), ".png")
    pr = book.data.get("print") or {}
    trim = trim or parse_trim(pr.get("trim") or "6x9")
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
    front = render_front(book, front_size, (int(0.25 * DPI), margin, margin, margin), theme, art, series)
    back = render_back(book, back_size, (margin, margin, int(0.25 * DPI), margin), theme,
                       str(book.data.get("blurb") or ""), str(book.data.get("tagline") or ""),
                       quotes_of(book), str(book.data.get("about_author") or "")[:600],
                       (px(BARCODE[0]), px(BARCODE[1])))
    wrap.paste(back, (0, 0))
    wrap.paste(front, (bl + tw + sw, 0))
    spine_text = pages >= SPINE_TEXT_MIN_PAGES and sw > px(0.25)
    if sw > 0:
        wrap.paste(render_spine(book, (sw, H), theme) if spine_text else gradient((sw, H), *THEMES[theme][:2]), (bl + tw, 0))
    out_png.parent.mkdir(parents=True, exist_ok=True)
    wrap.save(out_png, "PNG", dpi=(DPI, DPI))
    pdf = out_png.with_suffix(".pdf")
    wrap.save(pdf, "PDF", resolution=DPI)
    return {"png": out_png, "pdf": pdf, "spine_in": g["spine"], "width_in": g["width"], "height_in": g["height"],
            "spine_text": spine_text}


# ---- xAI image generation (optional, paid) ---------------------------------
IMAGE_URL = "https://api.x.ai/v1/images/generations"
IMAGE_MODEL = "grok-imagine-image"


def _urlopen(req, timeout=300):
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 (patched in tests)


def art_prompt(book: Book) -> str:
    desc = book.description or book.subtitle or book.title
    return (f"Book cover artwork, portrait, no text, no lettering, no logos. Atmospheric, evocative, "
            f"painterly illustration for the novel \"{book.title}\". Story: {desc[:900]}")


def generate_art(book: Book, prompt: str | None = None, model: str | None = None) -> Image.Image:
    key = os.environ.get("XAI_API_KEY", "").strip()
    if not key:
        raise ConfigError("XAI_API_KEY is not set, so Grok cover art is skipped.\n"
                          "Get a key at https://console.x.ai and run: export XAI_API_KEY=...  (image generation is billed by xAI)")
    body = {"model": model or IMAGE_MODEL, "prompt": prompt or art_prompt(book), "n": 1, "response_format": "b64_json"}
    req = urllib.request.Request(IMAGE_URL, data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with _urlopen(req) as r:
            item = json.load(r)["data"][0]
        if item.get("b64_json"):
            raw = base64.b64decode(item["b64_json"])
        else:
            with _urlopen(urllib.request.Request(item["url"])) as r2:
                raw = r2.read()
    except (urllib.error.URLError, KeyError, IndexError, ValueError) as e:
        raise ConfigError(f"xAI image request failed: {e}") from e
    import io
    return Image.open(io.BytesIO(raw)).convert("RGB")
