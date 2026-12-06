"""`seriousbooks status --json`: one-glance project summary for dashboards."""
from __future__ import annotations

import datetime
import re
from pathlib import Path

from .config import Book
from .convert import chapter_files


def _iso(ts: float) -> str:
    return datetime.datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


def series_of(book: Book) -> str:
    return str(book.data.get("series") or "").strip()


def number_of(book: Book):
    """Position in the series from `number:` (or series_number / book_number); int when whole, else float; None if unset."""
    for k in ("number", "series_number", "book_number"):
        v = book.data.get(k)
        if v not in (None, ""):
            try:
                f = float(str(v).strip().lstrip("#"))
                return int(f) if f == int(f) else f
            except ValueError:
                return None
    return None


def status_of(book: Book) -> str:
    """The optional `status:` field (drafting | review | published, or your own word); 'unset' when absent."""
    return str(book.data.get("status") or "").strip().lower() or "unset"


def project_status(book: Book, epubcheck: bool = False) -> dict:
    from . import kdp, revisions, versioning
    st = versioning.get_state(book)
    out: dict = {"title": book.title, "subtitle": book.subtitle, "series": series_of(book), "number": number_of(book), "status": status_of(book),
                 "master": str(book.master_dir) if book.master_dir else None,
                 "master_source": getattr(book, "master_source", "") or None,
                 "master_inherited": bool(book.master_dir and "master" not in (book.raw or {})),
                 "author": book.author, "folder": str(book.base), "version": versioning.book_version(book) or None,
                 "build": st.get("build", 0), "print_pages": st.get("print_pages")}
    from .wordcount import book_words
    total, chapters = book_words(book)
    out["chapters"] = chapters
    out["word_count"] = total
    out["words_note"] = "chapter body text only (no titles, front/back matter or scene-break marks); see README: How words are counted"
    epubs = sorted((book.base / "output").glob("*.epub"), key=lambda p: p.stat().st_mtime) if (book.base / "output").is_dir() else []
    last = None
    if epubs:
        p = epubs[-1]
        findings = kdp.check_epub(str(p))
        ec = {"status": "not run", "messages": []}
        if epubcheck:
            res = kdp.run_epubcheck(str(p))
            findings += res
            bad = [f for f in res if f.level == "error"]
            gone = bool(res) and res[0].msg.startswith("epubcheck not found")
            ec = {"status": "unavailable" if gone else "failed" if bad else "passed",
                  "messages": [str(f) for f in res if f.level != "info"][:10]}
        last = {"file": p.name, "edition": "author" if p.stem.endswith("_author") or "_author_" in p.stem else "reader", "epubcheck": ec, "built": _iso(p.stat().st_mtime), "size_bytes": p.stat().st_size,
                "kdp": {"errors": sum(f.level == "error" for f in findings), "warnings": sum(f.level == "warn" for f in findings),
                        "status": "fail" if any(f.level == "error" for f in findings) else "warn" if any(f.level == "warn" for f in findings) else "pass",
                        "messages": [str(f) for f in findings if f.level != "info"][:20]},
                "stale": any(f.stat().st_mtime > p.stat().st_mtime for f in chapter_files(book.chapters_dir, book.interludes_enabled())[0]) if book.chapters_dir.is_dir() else False}
    out["last_build"] = last
    bk = sorted((book.base / "backups").glob("*.zip")) if (book.base / "backups").is_dir() else []
    out["last_backup"] = {"file": bk[-1].name, "time": _iso(bk[-1].stat().st_mtime)} if bk else None
    revs = revisions.revisions(book)
    out["revisions"] = {"count": len(revs), "last": {"id": revs[-1]["id"], "time": revs[-1]["time"], "message": revs[-1]["message"]} if revs else None}
    out["serial"] = None
    if book.data.get("serial"):
        try:
            from . import serial
            plan = serial.release_plan(book)
            nxt = next((r for r in plan["releases"] if r["when"].date() >= datetime.date.today()), None)
            out["serial"] = {"drafted": plan["total"], "released": plan["released"], "buffer_chapters": plan["ready_unreleased"],
                             "releases_left": plan["future"], "scheduled_on_site": plan["on_site"],
                             "next_release": nxt["when"].isoformat() if nxt else None, "warnings": plan["warnings"]}
        except Exception as e:  # noqa: BLE001
            out["serial"] = {"error": str(e)}
    return out
