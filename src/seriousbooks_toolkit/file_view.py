"""Read and save book files for the GUI viewer (Markdown preview, text editor)."""
from __future__ import annotations

import os
import re
from html import escape
from html.parser import HTMLParser
from pathlib import Path

import markdown

from .config import Book, ConfigError
from .chapter_edit import backup_chapter

TEXT_EXT = {".md", ".txt", ".markdown", ".html", ".htm", ".json", ".yaml", ".yml", ".csv"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
KIND_BY_EXT = {
    ".md": "markdown", ".markdown": "markdown",
    ".txt": "text",
    ".html": "html", ".htm": "html",
    ".json": "json",
    ".yaml": "yaml", ".yml": "yaml",
    ".csv": "csv",
}
_ALLOWED = {
    "p", "div", "span", "br", "hr",
    "h1", "h2", "h3", "h4", "h5", "h6",
    "ul", "ol", "li", "em", "i", "strong", "b", "code", "pre", "blockquote",
    "a", "img", "table", "thead", "tbody", "tfoot", "tr", "th", "td",
    "dl", "dt", "dd", "sup", "sub", "del", "ins", "mark", "abbr",
}
_VOID = {"br", "hr", "img"}
_ATTR = {
    "a": {"href", "title"},
    "img": {"src", "alt", "title"},
    "td": {"colspan", "rowspan"},
    "th": {"colspan", "rowspan"},
    "code": {"class"},
    "pre": {"class"},
}
_SKIP = {"script", "style", "iframe", "object", "embed", "form", "link", "meta", "base", "noscript"}


def resolve_book_file(book: Book, rel: str) -> Path:
    """Resolve a file inside the book folder. Rejects path traversal and dot-named segments."""
    rel = (rel or "").replace("\\", "/").strip()
    if rel.startswith("/") or rel.startswith("~"):
        raise ConfigError("That file isn't in this book.")
    parts = [p for p in Path(rel).parts]
    if not rel or ".." in parts or any(p in (".", "") for p in parts):
        raise ConfigError("That file isn't in this book.")
    if any(p.startswith(".") for p in parts):
        raise ConfigError("That file isn't in this book.")
    base = book.base.resolve()
    path = (base / rel).resolve()
    if base not in path.parents:
        raise ConfigError("That file isn't in this book.")
    if not path.is_file():
        raise ConfigError("File not found.")
    return path


def _rel_out(book: Book, path: Path) -> str:
    return path.resolve().relative_to(book.base.resolve()).as_posix()


def _safe_url(value: str, attr: str) -> str:
    url = (value or "").strip()
    if not url:
        return ""
    low = url.lower()
    if low.startswith("javascript:") or low.startswith("data:") or low.startswith("vbscript:"):
        return ""
    if attr == "href":
        if low.startswith(("https:", "http:", "mailto:", "#")):
            return url
        # Relative paths only — no scheme.
        if ":" not in url.split("?", 1)[0].split("#", 1)[0]:
            return url
        return ""
    if attr == "src":
        if low.startswith("https:"):
            return url
        if ":" not in url.split("?", 1)[0].split("#", 1)[0]:
            return url
        return ""
    return ""


class _Sanitizer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag in _SKIP:
            if tag in {"script", "style", "noscript"}:
                self._skip += 1
            return
        if self._skip or tag not in _ALLOWED:
            return
        allowed = _ATTR.get(tag, set())
        bits = [tag]
        for name, value in attrs:
            name = (name or "").lower()
            if name not in allowed or name.startswith("on"):
                continue
            val = value or ""
            if name in {"href", "src"}:
                val = _safe_url(val, name)
                if not val:
                    continue
            bits.append(f'{name}="{escape(val, quote=True)}"')
        self.parts.append("<" + " ".join(bits) + (" />" if tag in _VOID else ">"))

    def handle_startendtag(self, tag: str, attrs) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() not in _VOID and tag.lower() in _ALLOWED and not self._skip:
            # already emitted void form when applicable
            if tag.lower() not in _VOID:
                self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in {"script", "style", "noscript"} and self._skip:
            self._skip -= 1
            return
        if self._skip or tag not in _ALLOWED or tag in _VOID:
            return
        self.parts.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if not self._skip and data:
            self.parts.append(escape(data, quote=False))

    def handle_comment(self, data: str) -> None:
        return


def sanitize_html(html: str) -> str:
    """Keep a safe subset of tags and attributes. Scripts and event handlers are dropped."""
    parser = _Sanitizer()
    try:
        parser.feed(html or "")
        parser.close()
    except Exception:
        return escape(html or "")
    return "".join(parser.parts)


def render_markdown(text: str) -> str:
    raw = markdown.markdown(
        text or "",
        extensions=["smarty", "tables", "fenced_code"],
        output_format="xhtml",
    )
    return sanitize_html(raw)


def _word_count(text: str) -> int:
    return len(re.findall(r"[^\W_]+(?:['\u2019\u2010\u2011-][^\W_]+)*", text or "", flags=re.UNICODE))


def read_book_file(book: Book, rel: str) -> dict:
    path = resolve_book_file(book, rel)
    ext = path.suffix.lower()
    rel_out = _rel_out(book, path)
    name = path.name
    if ext in IMAGE_EXT:
        return {"rel": rel_out, "name": name, "kind": "image", "text": None, "html": None, "words": 0}
    if ext not in TEXT_EXT:
        return {"rel": rel_out, "name": name, "kind": "download", "text": None, "html": None, "words": 0}
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise ConfigError("This file isn't plain text, so it can't be opened in the toolkit.") from None
    kind = KIND_BY_EXT.get(ext, "text")
    html = render_markdown(text) if kind == "markdown" else (sanitize_html(text) if kind == "html" else None)
    return {"rel": rel_out, "name": name, "kind": kind, "text": text, "html": html, "words": _word_count(text)}


def save_book_file(book: Book, rel: str, text: str) -> dict:
    path = resolve_book_file(book, rel)
    if path.suffix.lower() not in TEXT_EXT:
        raise ConfigError("This file can't be edited in the toolkit.")
    if text is None:
        raise ConfigError("Missing file text.")
    bak = backup_chapter(book, path)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    rel_out = _rel_out(book, path)
    return {"rel": rel_out, "name": path.name, "words": _word_count(text),
            "backup": bak.name if bak else None}
