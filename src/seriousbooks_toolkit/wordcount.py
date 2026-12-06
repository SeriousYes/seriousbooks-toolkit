"""One word counter for the whole toolkit (status, review, build changelog, revision history, library).

What it counts
--------------
* Body text of the chapter files in ``chapters_dir`` only: front matter, back matter and reference/
  sections are never counted, and neither are chapter titles (the first ``# Heading`` of a file).
* Markup is stripped first (Markdown, HTML tags, .docx formatting), then entities are decoded.
* Scene-break markers (``* * *``, ``***``, ``---``, a custom ``scene_break`` text) are not words, and neither is the ``#`` on a heading line.
* A word is a run of letters or digits, optionally joined by apostrophes or hyphens inside the
  run, the same way Microsoft Word counts: ``don't``, ``well-known`` and ``state-of-the-art`` are
  one word each (ASCII hyphen, Unicode hyphen U+2010, or non-breaking hyphen U+2011). Soft hyphens
  are ignored. An em dash, en dash or a double hyphen (``yes--no``) still splits into two words.
* Interlude files are skipped when ``sections.interludes`` is false, the same as the build.
* The placeholder chapter made by ``seriousbooks init`` is skipped once real chapters exist.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

from .config import Book
from .convert import Chapter, chapter_files, load_chapter, load_chapter_text

# Apostrophe or a single hyphen (ASCII, Unicode hyphen, non-breaking hyphen) joining word parts.
# En dash, em dash and minus are not hyphens here: they break the word, like Word.
WORD = re.compile(r"[^\W_]+(?:['\u2019\u2010\u2011\-][^\W_]+)*")
_SB = re.compile(r'<p class="sb">.*?</p>', re.S)
_BLOCK = re.compile(r"</?(?:p|div|h[1-6]|li|ul|ol|blockquote|tr|td|th|br|hr|section|header|pre)(?:\s[^>]*)?>", re.I)


def count_words(text: str) -> int:
    """Number of words in plain text (see the module docstring for the definition)."""
    text = text.replace("\u00ad", "")  # soft hyphen: Word ignores these
    return len(WORD.findall(text))


def _plain_body(html_body: str) -> str:
    """Strip markup without splitting a hyphenated word around an inline tag (well-<em>known</em>)."""
    html_body = _SB.sub(" ", html_body)
    html_body = _BLOCK.sub(" ", html_body)
    html_body = re.sub(r"<[^>]+>", "", html_body)
    return html.unescape(html_body)


def chapter_words(ch: Chapter) -> int:
    """Words in one loaded chapter (body only; scene-break markers excluded)."""
    return count_words(_plain_body(ch.body))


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
