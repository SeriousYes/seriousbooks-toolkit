"""`seriouswriter status --json`: one-glance project summary for dashboards."""
from __future__ import annotations

import datetime
import re
from pathlib import Path

from .config import Book
from .convert import find_files, load_chapter


def _iso(ts: float) -> str:
    return datetime.datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


def project_status(book: Book, epubcheck: bool = False) -> dict:
    from . import kdp, revisions, versioning
    st = versioning.get_state(book)
    out: dict = {"title": book.title, "author": book.author, "folder": str(book.base), "version": versioning.book_version(book) or None,
                 "build": st.get("build", 0), "print_pages": st.get("print_pages")}
    chapters = []
    if book.chapters_dir.is_dir():
        for f in find_files(book.chapters_dir):
            c = load_chapter(f, book.scene_break)
            chapters.append({"file": f.name, "title": c.title, "words": len(re.findall(r"[A-Za-z0-9']+", c.text))})
    out["chapters"] = chapters
    out["word_count"] = sum(c["words"] for c in chapters)
    epubs = sorted((book.base / "output").glob("*.epub"), key=lambda p: p.stat().st_mtime) if (book.base / "output").is_dir() else []
    last = None
    if epubs:
        p = epubs[-1]
        findings = kdp.check_epub(str(p))
        if epubcheck:
            findings += kdp.run_epubcheck(str(p))
        last = {"file": p.name, "built": _iso(p.stat().st_mtime), "size_bytes": p.stat().st_size,
                "kdp": {"errors": sum(f.level == "error" for f in findings), "warnings": sum(f.level == "warn" for f in findings),
                        "status": "fail" if any(f.level == "error" for f in findings) else "warn" if any(f.level == "warn" for f in findings) else "pass",
                        "messages": [str(f) for f in findings if f.level != "info"][:20]},
                "stale": any(f.stat().st_mtime > p.stat().st_mtime for f in find_files(book.chapters_dir)) if book.chapters_dir.is_dir() else False}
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
