"""Read, save and open chapter files for the GUI editor."""
from __future__ import annotations

import datetime
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .config import Book, ConfigError
from .convert import load_chapter, load_chapter_text
from .wordcount import book_files, chapter_words

BACKUP_KEEP = 5
TEXT_EXT = {".md", ".txt", ".markdown"}
DOCX_EXT = {".docx"}


def resolve_chapter(book: Book, rel: str) -> Path:
    """Resolve a chapter path inside the book folder. Rejects path traversal and non-chapter files."""
    rel = (rel or "").replace("\\", "/").strip()
    if rel.startswith("/") or rel.startswith("~"):
        raise ConfigError("That file isn't a chapter in this book.")
    parts = Path(rel).parts
    if not rel or ".." in parts or any(p in (".", "") for p in parts):
        raise ConfigError("That file isn't a chapter in this book.")
    base = book.base.resolve()
    path = (base / rel).resolve()
    if base not in path.parents:
        raise ConfigError("That file isn't a chapter in this book.")
    from .matter import matter_files
    allowed = {p.resolve() for p in book_files(book)} | matter_files(book)
    if path not in allowed:
        raise ConfigError("That file isn't a chapter in this book.")
    if not path.is_file():
        raise ConfigError("Chapter file not found.")
    return path


def read_chapter(book: Book, rel: str) -> dict:
    path = resolve_chapter(book, rel)
    ext = path.suffix.lower()
    rel_out = path.resolve().relative_to(book.base.resolve()).as_posix()
    if ext in DOCX_EXT:
        return {"rel": rel_out, "name": path.name, "kind": "docx", "text": None,
                "words": chapter_words(load_chapter(path, book.scene_break))}
    if ext not in TEXT_EXT:
        raise ConfigError("This chapter type can't be edited in the toolkit.")
    text = path.read_text(encoding="utf-8")
    ch = load_chapter_text(path.name, text.encode("utf-8"), book.scene_break)
    return {"rel": rel_out, "name": path.name, "kind": "text", "text": text, "words": chapter_words(ch)}


def _backup_dir(book: Book) -> Path:
    d = book.base / "output" / ".chapter-backups"
    d.mkdir(parents=True, exist_ok=True)
    return d


def backup_chapter(book: Book, path: Path) -> Path | None:
    """Copy the current file to output/.chapter-backups/ and keep the last few for this name."""
    if not path.is_file():
        return None
    d = _backup_dir(book)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = d / f"{path.name}.{stamp}.bak"
    n = 2
    while dest.exists():
        dest = d / f"{path.name}.{stamp}-{n}.bak"
        n += 1
    shutil.copy2(path, dest)
    prev = sorted(d.glob(f"{path.name}.*.bak"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in prev[BACKUP_KEEP:]:
        try:
            old.unlink()
        except OSError:
            pass
    return dest


def save_chapter(book: Book, rel: str, text: str) -> dict:
    path = resolve_chapter(book, rel)
    if path.suffix.lower() not in TEXT_EXT:
        raise ConfigError("This chapter type can't be edited in the toolkit. Open it in Word instead.")
    if text is None:
        raise ConfigError("Missing chapter text.")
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
    ch = load_chapter_text(path.name, text.encode("utf-8"), book.scene_break)
    rel_out = path.resolve().relative_to(book.base.resolve()).as_posix()
    return {"rel": rel_out, "name": path.name, "words": chapter_words(ch),
            "backup": bak.name if bak else None}


def open_chapter(book: Book, rel: str) -> dict:
    """Open a chapter (typically .docx) with the OS default app, not in the browser."""
    path = resolve_chapter(book, rel)
    try:
        if sys.platform == "win32":
            os.startfile(path)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.run(["open", str(path)], check=False, timeout=10)
        else:
            subprocess.run(["xdg-open", str(path)], check=False, timeout=10)
        opened = True
    except Exception:  # noqa: BLE001
        opened = False
    rel_out = path.resolve().relative_to(book.base.resolve()).as_posix()
    return {"ok": opened, "path": str(path), "rel": rel_out}
