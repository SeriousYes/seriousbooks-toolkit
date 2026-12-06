"""Advance Reader Copies: a notice page, an optional watermark line per chapter, the reviewer in the file name."""
from __future__ import annotations

import re
import uuid

from .convert import esc

DEFAULT_NOTICE = ("This is an uncorrected advance copy, shared for review only. The finished book may differ, "
                  "so please check quotes against the published edition. Please do not sell, share or upload this file.")


def settings(book, reviewer: str = "", watermark: bool | None = None) -> dict:
    cfg = book.data.get("arc") if isinstance(book.data.get("arc"), dict) else {}
    return {"reviewer": (reviewer or "").strip(),
            "watermark": bool(cfg.get("watermark", False)) if watermark is None else bool(watermark),
            "notice": str(cfg.get("notice") or DEFAULT_NOTICE).strip(),
            "release": str(cfg.get("release_date") or "").strip()}


def mark_text(arc: dict) -> str:
    return "Advance Reader Copy" + (f" for {arc['reviewer']}" if arc["reviewer"] else "") + " \u2014 not for sale"


def notice_body(book, arc: dict) -> str:
    lines = [f'<section class="arc-notice" epub:type="frontmatter"><h1>Advance Reader Copy \u2014 not for sale</h1>',
             f"<p><em>{esc(book.title)}</em> by {esc(book.author)}</p>"]
    if arc["release"]:
        lines.append(f"<p>Publication date: {esc(arc['release'])}</p>")
    if arc["reviewer"]:
        lines.append(f"<p>Prepared for {esc(arc['reviewer'])}</p>")
    lines.append(f"<p>{esc(arc['notice'])}</p></section>")
    return "".join(lines)


def watermark_chapter(section: str, arc: dict) -> str:
    """Add the watermark line right after the chapter heading (or heading block)."""
    line = f'<p class="arc-mark">{esc(mark_text(arc))}</p>'
    for tag in ("</header>", "</h1>"):
        i = section.find(tag)
        if i != -1:
            return section[:i + len(tag)] + line + section[i + len(tag):]
    i = section.find(">")
    return section[:i + 1] + line + section[i + 1:]


def slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-") or "reviewer"


def identifier(base_id: str, reviewer: str) -> str:
    return "urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, f"{base_id}:arc:{reviewer}"))
