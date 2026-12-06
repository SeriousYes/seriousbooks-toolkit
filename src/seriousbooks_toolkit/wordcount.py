"""One word counter for the whole toolkit (status, review, build changelog, revision history, library).

What it counts
--------------
* Body text of the chapter files in ``chapters_dir`` only: front matter, back matter and reference/
  sections are never counted, and neither are chapter titles (the first ``# Heading`` of a file).
* Markup is stripped first (Markdown, HTML tags, .docx formatting), then entities are decoded.
* Scene-break markers (``* * *``, ``***``, a custom ``scene_break`` text) are not words.
* A word is a run of letters or digits, optionally joined by apostrophes or hyphens inside the
  run: ``don't`` and ``well-known`` are one word each; ``yes--no`` or an em dash split into two.
* Interlude files are skipped when ``sections.interludes`` is false, the same as the build.
* The placeholder chapter made by ``seriousbooks init`` is skipped once real chapters exist.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

from .config import Book
from .convert import Chapter, chapter_files, load_chapter, load_chapter_text

WORD = re.compile(r"[^\W_]+(?:['\u2019\-][^\W_]+)*")
_SB = re.compile(r'<p class="sb">.*?</p>', re.S)


def count_words(text: str) -> int:
    """Number of words in plain text (see the module docstring for the definition)."""
    return len(WORD.findall(text))


def chapter_words(ch: Chapter) -> int:
    """Words in one loaded chapter (body only; scene-break markers excluded)."""
    html_body = _SB.sub(" ", ch.body)
    return count_words(html.unescape(re.sub(r"<[^>]+>", " ", html_body)))


def source_words(name: str, data: bytes, scene_break: str = "* * *") -> int:
    """Words in a chapter source file given as bytes (used by revision snapshots)."""
    return chapter_words(load_chapter_text(name, data, scene_break))


def book_files(book: Book) -> list[Path]:
    """The chapter files that count: the same set the build uses."""
    if not book.chapters_dir.is_dir():
        return []
    return chapter_files(book.chapters_dir, book.interludes_enabled())[0]


def book_words(book: Book) -> tuple[int, list[dict]]:
    """(total words, [{file, title, words}]) for the whole book."""
    rows = []
    for f in book_files(book):
        c = load_chapter(f, book.scene_break)
        rows.append({"file": f.name, "title": c.title, "words": chapter_words(c)})
    return sum(r["words"] for r in rows), rows
