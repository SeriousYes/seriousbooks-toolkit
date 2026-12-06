"""`seriousbooks social`: launch materials for review. Writes files only; never posts anything."""
from __future__ import annotations

import io
import json
import os
import re
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw

from .config import Book
from .cover import THEMES, draw_lines, fit_cover, fit_text, font, gradient, quotes_of
from . import grok as _grok
from .grok import DEFAULT_MODEL, GrokError, NO_KEY_MSG, parse_reply, safe_print
from .profile import PLATFORMS

SIZES = {"instagram-square": (1080, 1080), "instagram-portrait": (1080, 1350),
         "story-tiktok": (1080, 1920), "x-landscape": (1600, 900)}
LIMITS = {"x": 280, "bluesky": 300, "threads": 500}
DEFAULT_PLATFORMS = ["instagram", "x", "tiktok", "facebook", "threads", "bluesky"]


def hashtags(book: Book) -> list[str]:
    tags = [re.sub(r"[^A-Za-z0-9]", "", s.title()) for s in book.subjects[:4]]
    tags += ["NewBook", "AmazonKindle", "IndieAuthor", "BookTok"]
    return ["#" + t for t in dict.fromkeys(t for t in tags if t)]


def template_copy(book: Book, platforms: list[str]) -> dict:
    hook = (book.description.split(". ")[0].strip(". ") + ".") if book.description else f"{book.title} is out now."
    tags = hashtags(book)
    posts = {}
    for p in platforms:
        text = f"NEW BOOK: {book.title}" + (f" ({book.subtitle})" if book.subtitle else "") + f" by {book.author}.\n\n{hook}"
        body_tags = " ".join(tags[:3] if p in LIMITS else tags)
        full = f"{text}\n\n{body_tags}"
        if p in LIMITS and len(full) > LIMITS[p]:
            full = full[:LIMITS[p] - len(body_tags) - 5].rstrip() + "...\n\n" + body_tags
        posts[p] = {"post": full, "hashtags": body_tags}
    scripts = [{"hook": f"What would you do if {hook.lower().rstrip('.')}?",
                "beats": ["Show the cover for two seconds", "Read one line from the book to camera",
                          "Say who the book is for in one sentence"], "cta": f"{book.title} is out now. Link in bio."},
               {"hook": "Three things I wish I knew before finishing this book",
                "beats": ["Thing one", "Thing two", "Thing three, then show the cover"], "cta": "Tell me what you're reading next."}]
    return {"posts": posts, "scripts": scripts, "source": "template"}


def grok_copy(book: Book, platforms: list[str], call=None, model: str | None = None) -> dict:
    call = call or _grok.call_api
    key = os.environ.get("XAI_API_KEY", "").strip()
    if not key:
        raise GrokError(NO_KEY_MSG)
    model = model or book.grok_model or os.environ.get("XAI_MODEL") or DEFAULT_MODEL
    msg = [{"role": "system", "content": "You write honest, non-spammy book launch copy for indie authors. Reply with ONLY a JSON object."},
           {"role": "user", "content": (
               f"Book: {book.title} by {book.author}. {book.subtitle}\nDescription: {book.description}\n"
               f"Platforms: {', '.join(platforms)} (X max 280 chars, Bluesky 300, Threads 500).\n"
               'Return {"posts": {platform: {"post": str, "hashtags": str}}, "scripts": '
               '[{"hook": str, "beats": [str], "cta": str}]} with 3 short TikTok/Reel script ideas. '
               "No invented facts, no claims about reviews or sales.")}]
    safe_print("Asking Grok for launch copy...")
    d = parse_reply(call(msg, model, key, task="social"))
    d["source"] = f"grok ({model})"
    return d


def _card(size, theme, cover: Image.Image | None):
    top, bottom, fg, accent = THEMES[theme]
    return gradient(size, top, bottom), fg, accent


def quote_graphic(book: Book, size, q: dict, theme: str) -> Image.Image:
    im, fg, accent = _card(size, theme, None)
    d = ImageDraw.Draw(im)
    w, h = size
    m = int(w * 0.1)
    f = font("serif", int(min(w, h) * 0.055))
    lines = textwrap.wrap(f"\u201c{q['text']}\u201d", max(12, int((w - 2 * m) / (f.size * 0.56))))
    y = int(h * 0.5 - len(lines) * f.size * 0.7)
    y = draw_lines(d, lines, f, w // 2, y, fg, 1.4)
    who = " ".join(x for x in (q.get("attribution"), q.get("source")) if x)
    if who:
        af = font("bold", int(f.size * 0.6))
        draw_lines(d, ["\u2014 " + who], af, w // 2, y + int(f.size * 0.4), accent)
    tf, tl = fit_text(d, book.title.upper(), "bold", w - 2 * m, int(h * 0.04), 18)
    draw_lines(d, tl, tf, w // 2, h - m - int(tf.size * 1.3 * len(tl)), fg)
    return im


def announce_graphic(book: Book, size, theme: str, cover: Image.Image | None) -> Image.Image:
    im, fg, accent = _card(size, theme, cover)
    d = ImageDraw.Draw(im)
    w, h = size
    wide = w > h
    if cover is not None:
        ch = int(h * (0.8 if wide else 0.58))
        cw = int(ch * cover.width / cover.height)
        c = cover.resize((cw, ch), Image.LANCZOS)
        pos = (int(w * 0.08), (h - ch) // 2) if wide else ((w - cw) // 2, int(h * 0.1))
        im.paste(c, pos)
    tx = int(w * 0.62) if wide else w // 2
    tw = int(w * 0.34) if wide else int(w * 0.8)
    f0 = font("bold", int(h * 0.05 if wide else w * 0.07))
    ty = int(h * 0.3) if wide else int(h * 0.72)
    ty = draw_lines(d, ["OUT NOW"], f0, tx, ty, accent)
    f, lines = fit_text(d, book.title, "bold", tw, int(h * 0.09 if wide else w * 0.075), 24)
    ty = draw_lines(d, lines, f, tx, ty + 10, fg)
    draw_lines(d, [f"by {book.author}"], font("serif", int(f.size * 0.6)), tx, ty + 10, fg)
    return im


def make_social(book: Book, out_dir: Path, theme: str = "midnight", platforms: list[str] | None = None,
                use_grok: bool = True, call=None, model: str | None = None) -> dict:
    platforms = platforms or [p for p in (book.data.get("social") or {}) if p in PLATFORMS] or DEFAULT_PLATFORMS
    note = ""
    copy = None
    if use_grok:
        try:
            copy = grok_copy(book, platforms, call or _grok.call_api, model)
        except GrokError as e:
            note = str(e).splitlines()[0] + " Using template copy instead."
            safe_print(note)
    if copy is None:
        copy = template_copy(book, platforms)
    out_dir.mkdir(parents=True, exist_ok=True)
    md = [f"# Launch materials: {book.title}", "", f"Copy source: {copy['source']}. Review and edit before posting. Nothing was posted.", ""]
    for p in platforms:
        item = (copy.get("posts") or {}).get(p) or template_copy(book, [p])["posts"][p]
        md += [f"## {PLATFORMS.get(p, (p,))[0]}", "", str(item.get("post", "")), ""]
        if item.get("hashtags") and item["hashtags"] not in str(item.get("post", "")):
            md += [str(item["hashtags"]), ""]
    md += ["## TikTok / Reel script ideas", ""]
    for i, s in enumerate(copy.get("scripts") or [], 1):
        md += [f"### Idea {i}: {s.get('hook', '')}", ""] + [f"- {b}" for b in s.get("beats", [])] + [f"- CTA: {s.get('cta', '')}", ""]
    (out_dir / "posts.md").write_text("\n".join(md), encoding="utf-8")
    cover = None
    cp = book.cover
    if cp:
        cover = Image.open(io.BytesIO(cp.read_bytes())).convert("RGB")
    files = []
    for name, size in SIZES.items():
        p = out_dir / f"announce_{name}.png"
        announce_graphic(book, size, theme, cover).save(p)
        files.append(p)
        for i, q in enumerate(quotes_of(book)[:3], 1):
            qp = out_dir / f"quote{i}_{name}.png"
            quote_graphic(book, size, q, theme).save(qp)
            files.append(qp)
    return {"posts": out_dir / "posts.md", "images": files, "note": note, "source": copy["source"]}
