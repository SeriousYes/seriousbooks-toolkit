"""Pictures of boxes and story blocks (PNG), for Patreon, social posts or a newsletter.

Any LitRPG box (system, stats, quest, level up, skill, item) and any story block (text messages,
letter, sign) in a chapter can be saved as a picture. Drawn with Pillow and the fonts that ship with
the toolkit, so it needs no browser and no network. Colours match the Royal Road look (or a saved
style from `litrpg: styles:`). Everything is drawn from your own chapter text; nothing is uploaded.
"""
from __future__ import annotations

import re
from importlib import resources
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import statbox as sx
from . import storyblocks as sb
from .config import Book, ConfigError

BACKGROUNDS = {"dark": (16, 18, 22, 255), "light": (244, 241, 234, 255), "transparent": (0, 0, 0, 0)}
_FONT_DIRS = {"sans": "source-sans-3", "serif": "merriweather"}


def _font(family: str, style: str, size: int) -> ImageFont.FreeTypeFont:
    d = Path(str(resources.files("seriousbooks_toolkit").joinpath("fonts") / _FONT_DIRS[family]))
    name = {"regular": "Regular", "bold": "Bold", "italic": "Italic"}[style] + ".ttf"
    return ImageFont.truetype(str(d / name), size)


def _rgb(c: str) -> tuple:
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def _wrap(draw, text: str, font, maxw: float) -> list[str]:
    lines: list[str] = []
    for para in (text or "").split("\n"):
        cur = ""
        for word in para.split(" "):
            trial = (cur + " " + word).strip()
            if cur and draw.textlength(trial, font=font) > maxw:
                lines.append(cur)
                cur = word
            else:
                cur = trial
        lines.append(cur)
    return lines


class _Page:
    """Collect drawing steps first (so the height is known), then paint them."""

    def __init__(self, width: int, bg):
        self.w = width
        self.bg = bg
        self.steps: list = []
        self.h = 0
        self._d = ImageDraw.Draw(Image.new("RGBA", (8, 8)))

    def measure(self, text, font, maxw):
        return _wrap(self._d, text, font, maxw)

    def add(self, height: int, fn):
        self.steps.append((self.h, fn))
        self.h += height

    def paint(self, pad: int) -> Image.Image:
        img = Image.new("RGBA", (self.w, self.h + 2 * pad), self.bg)
        d = ImageDraw.Draw(img)
        for y, fn in self.steps:
            fn(d, pad + y)
        return img


def _text_lines(page, x, text, font, maxw, fill, align="left", lead=1.3):
    """Queue wrapped lines; returns the height used."""
    lines = page.measure(text, font, maxw)
    lh = int(font.size * lead)

    def draw(d, y, lines=lines):
        for i, ln in enumerate(lines):
            tw = d.textlength(ln, font=font)
            tx = x if align == "left" else (x + maxw - tw if align == "right" else x + (maxw - tw) / 2)
            d.text((tx, y + i * lh), ln, font=font, fill=fill)
    return lines, lh, draw


def render(block, styles: dict | None = None, width: int = 1080, background: str = "dark") -> Image.Image:
    """A PNG-ready image of one Box or Story. `width` is the picture width in pixels (400-3000)."""
    if background not in BACKGROUNDS:
        raise ConfigError(f"background must be one of {', '.join(BACKGROUNDS)}")
    width = max(400, min(3000, int(width)))
    pad = int(width * 0.05)
    inner = width - 2 * pad
    page = _Page(width, BACKGROUNDS[background])
    unit = width / 1080
    if isinstance(block, sx.Box):
        _litrpg(page, block, styles, inner, pad, unit)
    elif block.kind == "chat":
        _chat(page, block, inner, pad, unit)
    elif block.kind == "letter":
        _letter(page, block, inner, pad, unit)
    else:
        _sign(page, block, styles, inner, pad, unit)
    return page.paint(pad)


def _frame(d, box, style: str, color, unit: float, radius: int = 0):
    x0, y0, x1, y1 = box
    t = max(2, int(3 * unit))
    if style == "plain":
        d.rectangle((x0, y0, x0 + t * 2, y1), fill=color)
    elif style == "double":
        d.rounded_rectangle(box, radius, outline=color, width=t)
        g = t * 3
        d.rounded_rectangle((x0 + g, y0 + g, x1 - g, y1 - g), max(0, radius - g), outline=color, width=max(1, t // 2))
    elif style == "console":
        step = int(14 * unit)
        for x in range(int(x0), int(x1), step * 2):
            d.line((x, y0, min(x + step, x1), y0), fill=color, width=t)
            d.line((x, y1, min(x + step, x1), y1), fill=color, width=t)
        for y in range(int(y0), int(y1), step * 2):
            d.line((x0, y, x0, min(y + step, y1)), fill=color, width=t)
            d.line((x1, y, x1, min(y + step, y1)), fill=color, width=t)
    else:
        d.rounded_rectangle(box, radius, outline=color, width=t)


def _litrpg(page: _Page, box: sx.Box, styles, inner: int, pad: int, unit: float):
    bg, bar, fg = sx.style_colors(box.kind, (styles or {}).get(box.style))
    frame = sx.frame_of(box.style, styles, sx.DEFAULT_STYLE)
    size = int(40 * unit)
    f, fb = _font("sans", "regular", size), _font("sans", "bold", size)
    ip = int(26 * unit)
    tw = inner - 2 * ip
    y0 = page.h
    rows: list = []                                 # (height, painter)
    if box.title:
        lines = page.measure(box.title, fb, tw)
        lh = int(size * 1.3)
        rows.append(("bar", len(lines) * lh + int(24 * unit), lines, lh))
    for r in box.rows:
        if r[0] == "kv":
            kw = page.measure(r[1], fb, tw * 0.55)
            vw = page.measure(r[2], f, tw * 0.55)
            lh = int(size * 1.3)
            rows.append(("kv", max(len(kw), len(vw)) * lh + int(14 * unit), (kw, vw), lh))
        elif r[0] == "msg":
            lines = page.measure(r[1], f, tw)
            lh = int(size * 1.3)
            rows.append(("msg", len(lines) * lh + int(18 * unit), lines, lh))
        elif r[0] == "li":
            lines = page.measure(r[1], f, tw - int(30 * unit))
            lh = int(size * 1.3)
            rows.append(("li", len(lines) * lh + int(12 * unit), lines, lh))
        else:
            rows.append(("rule", int(22 * unit), None, 0))
    if not rows:
        rows.append(("msg", int(size * 2), [""], int(size * 1.3)))
    total = sum(r[1] for r in rows) + int(12 * unit)
    x0 = pad

    def paint(d, y):
        d.rounded_rectangle((x0, y, x0 + inner, y + total), int(18 * unit), fill=_rgb(bg))
        cy = y
        for kind, h, data, lh in rows:
            if kind == "bar":
                d.rounded_rectangle((x0, cy, x0 + inner, cy + h + int(6 * unit)), int(18 * unit), fill=_rgb(bar))
                for i, ln in enumerate(data):
                    d.text((x0 + (inner - d.textlength(ln, font=fb)) / 2, cy + int(12 * unit) + i * lh), ln, font=fb, fill=_rgb(fg))
            elif kind == "kv":
                kw, vw = data
                for i, ln in enumerate(kw):
                    d.text((x0 + ip, cy + int(7 * unit) + i * lh), ln, font=fb, fill=_rgb(fg))
                for i, ln in enumerate(vw):
                    d.text((x0 + inner - ip - d.textlength(ln, font=f), cy + int(7 * unit) + i * lh), ln, font=f, fill=_rgb(fg))
            elif kind == "msg":
                for i, ln in enumerate(data):
                    d.text((x0 + (inner - d.textlength(ln, font=f)) / 2, cy + int(9 * unit) + i * lh), ln, font=f, fill=_rgb(fg))
            elif kind == "li":
                d.text((x0 + ip, cy + int(6 * unit)), "\u2022", font=f, fill=_rgb(fg))
                for i, ln in enumerate(data):
                    d.text((x0 + ip + int(30 * unit), cy + int(6 * unit) + i * lh), ln, font=f, fill=_rgb(fg))
            else:
                d.line((x0 + ip, cy + h // 2, x0 + inner - ip, cy + h // 2), fill=_rgb(fg), width=max(1, int(2 * unit)))
            cy += h
        _frame(d, (x0, y, x0 + inner, y + total), frame, _rgb(fg), unit, int(18 * unit))
    page.add(total, paint)


def _chat(page: _Page, s: sb.Story, inner: int, pad: int, unit: float):
    size = int(38 * unit)
    f, fb, fi = _font("sans", "regular", size), _font("sans", "bold", int(size * 0.8)), _font("sans", "italic", int(size * 0.8))
    maxw = int(inner * 0.74)
    ip = int(22 * unit)
    lh = int(size * 1.3)
    if s.title:
        lines = page.measure(s.title, _font("sans", "bold", size), inner)
        h = len(lines) * lh + int(18 * unit)
        fbt = _font("sans", "bold", size)
        page.add(h, lambda d, y, lines=lines: [d.text((pad + (inner - d.textlength(ln, font=fbt)) / 2, y + i * lh), ln, font=fbt, fill=(230, 235, 242)) for i, ln in enumerate(lines)])
    for r in s.rows:
        if r[0] == "note":
            lines = page.measure(r[1], fi, inner)
            page.add(len(lines) * int(size * 1.1) + int(22 * unit), lambda d, y, lines=lines: [
                d.text((pad + (inner - d.textlength(ln, font=fi)) / 2, y + int(8 * unit) + i * int(size * 1.1)), ln, font=fi, fill=(170, 176, 186))
                for i, ln in enumerate(lines)])
            continue
        right = r[4] == "right"
        bg, fg = sb.RR["right" if right else "left"]
        body = page.measure(r[2], f, maxw - 2 * ip)
        who = r[1] + (f"  {r[3]}" if r[3] else "")
        bw = int(max([page._d.textlength(ln, font=f) for ln in body] + [page._d.textlength(who, font=fb)]) + 2 * ip)
        bh = int(size * 0.8 * 1.3) + len(body) * lh + int(26 * unit)
        x = pad + inner - bw if right else pad

        def paint(d, y, body=body, who=who, bw=bw, bh=bh, x=x, bg=bg, fg=fg):
            d.rounded_rectangle((x, y, x + bw, y + bh), int(30 * unit), fill=_rgb(bg))
            d.text((x + ip, y + int(12 * unit)), who, font=fb, fill=_rgb(fg))
            for i, ln in enumerate(body):
                d.text((x + ip, y + int(12 * unit) + int(size * 0.8 * 1.3) + i * lh), ln, font=f, fill=_rgb(fg))
        page.add(bh + int(16 * unit), paint)


def _letter(page: _Page, s: sb.Story, inner: int, pad: int, unit: float):
    size = int(36 * unit)
    fi, fr = _font("serif", "italic", size), _font("serif", "regular", int(size * 0.85))
    ip = int(44 * unit)
    tw = inner - 2 * ip
    lh = int(size * 1.55)
    items: list = []
    if s.title:
        items.append(("date", page.measure(s.title, fr, tw), 0))
    for r in s.rows:
        items.append(("sig" if r[0] == "signed" else "p", page.measure(("\u2014 " if r[0] == "signed" else "") + r[1], fi, tw), int(10 * unit)))
    total = sum(len(i[1]) * lh + i[2] for i in items) + 2 * ip

    def paint(d, y):
        d.rounded_rectangle((pad, y, pad + inner, y + total), int(10 * unit), fill=(246, 239, 224), outline=(196, 180, 150), width=max(2, int(3 * unit)))
        cy = y + ip
        for kind, lines, gap in items:
            fnt = fr if kind == "date" else fi
            for i, ln in enumerate(lines):
                tx = pad + ip if kind == "p" else pad + inner - ip - d.textlength(ln, font=fnt)
                d.text((tx, cy + i * lh), ln, font=fnt, fill=(43, 33, 24))
            cy += len(lines) * lh + gap
    page.add(total, paint)


def _sign(page: _Page, s: sb.Story, styles, inner: int, pad: int, unit: float):
    spec = (styles or {}).get(s.style) or {}
    bg, fg = sb.RR["sign"]
    if spec.get("bg"):
        bg, _bar, fg = sx.style_colors(None, spec)
    frame = sx.frame_of(s.style, styles, "double")
    size = int(46 * unit)
    fb = _font("sans", "bold", size)
    fh = _font("sans", "bold", int(size * 1.25))
    ip = int(44 * unit)
    tw = inner - 2 * ip
    items: list = []
    if s.title:
        items.append(("head", page.measure(s.title, fh, tw)))
    for r in s.rows:
        if r[0] == "rule":
            items.append(("rule", None))
        else:
            items.append(("head" if r[0] == "head" else "line", page.measure(r[1], fh if r[0] == "head" else fb, tw)))
    lh = int(size * 1.35)
    total = sum(int(26 * unit) if k == "rule" else len(v) * lh + int(10 * unit) for k, v in items) + 2 * ip

    def paint(d, y):
        d.rounded_rectangle((pad, y, pad + inner, y + total), int(14 * unit), fill=_rgb(bg))
        cy = y + ip
        for kind, lines in items:
            if kind == "rule":
                d.line((pad + ip * 2, cy + int(13 * unit), pad + inner - ip * 2, cy + int(13 * unit)), fill=_rgb(fg), width=max(1, int(3 * unit)))
                cy += int(26 * unit)
                continue
            fnt = fh if kind == "head" else fb
            for i, ln in enumerate(lines):
                d.text((pad + (inner - d.textlength(ln, font=fnt)) / 2, cy + i * lh), ln, font=fnt, fill=_rgb(fg))
            cy += len(lines) * lh + int(10 * unit)
        inset = int(14 * unit)
        _frame(d, (pad + inset, y + inset, pad + inner - inset, y + total - inset), frame, _rgb(fg), unit, int(8 * unit))
    page.add(total, paint)


# ---- finding the blocks in a chapter and writing files ------------------------------------------------------------
def blocks_in(body_html: str) -> list:
    """Every LitRPG box and story block in a chapter body, in reading order, as Box / Story objects."""
    found = []
    for m in sx._DIV.finditer(body_html):
        found.append((m.start(), sx.from_epub_html(m)))
    for m in sb._DIV.finditer(body_html):
        found.append((m.start(), sb.from_epub_html(m)))
    return [b for _pos, b in sorted(found, key=lambda t: t[0])]


def describe(block) -> dict:
    if isinstance(block, sx.Box):
        return {"group": "LitRPG box", "label": block.label, "title": block.title}
    return {"group": "Story block", "label": block.label, "title": block.title}


def chapter_blocks(book: Book, index: int) -> list[dict]:
    from .serial import load_chapters
    chs = load_chapters(book.chapters_dir, book.scene_break)
    if not 1 <= index <= len(chs):
        raise ConfigError(f"chapter number out of range 1-{len(chs)}: {index}")
    return [{"n": i, **describe(b)} for i, b in enumerate(blocks_in(chs[index - 1].body), 1)]


def export(book: Book, index: int, n: int | None = None, out_dir: Path | None = None, width: int = 1080,
           background: str = "dark") -> list[Path]:
    """Write picture(s) for block `n` (1-based) of chapter `index`, or all of them. Returns the files."""
    from .serial import load_chapters
    chs = load_chapters(book.chapters_dir, book.scene_break)
    if not 1 <= index <= len(chs):
        raise ConfigError(f"chapter number out of range 1-{len(chs)}: {index}")
    blocks = blocks_in(chs[index - 1].body)
    if not blocks:
        raise ConfigError(f"chapter {index} has no LitRPG boxes or story blocks to save as pictures")
    if n is not None and not 1 <= n <= len(blocks):
        raise ConfigError(f"chapter {index} has {len(blocks)} box(es); pick a number from 1 to {len(blocks)}")
    out = Path(out_dir) if out_dir else book.base / "output" / "pictures"
    out.mkdir(parents=True, exist_ok=True)
    files = []
    for i, b in enumerate(blocks, 1):
        if n is not None and i != n:
            continue
        slug = re.sub(r"[^a-z0-9]+", "-", (getattr(b, "label", "") + "-" + (b.title or "")).lower()).strip("-")[:40] or "box"
        f = out / f"ch{index:02d}-{i}-{slug}.png"
        render(b, book.box_styles, width, background).save(f)
        files.append(f)
    return files
