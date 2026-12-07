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



TEMP_SUFFIXES = {".tmp", ".temp", ".bak", ".swp", ".orig", ".part", ".crdownload"}
REVIEW_COUNTS = ("timeline", "plot", "repeated_words", "repeated_phrases", "aiisms", "unread")
_BAND_HIGH = 1.25
_BAND_LOW = 0.75


def normalize_output_rel(rel: str | Path) -> str | None:
    """POSIX path under output/, or None if the file should stay off the Files list.

    Skips any path with a dot-named segment (.grok-cache, .chapter-backups, .gitkeep)
    and temp or backup suffixes (.bak, .tmp, ...). Accepts Windows backslashes.
    """
    parts = [part for part in str(rel or "").replace("\\", "/").split("/") if part and part != "."]
    if not parts or ".." in parts:
        return None
    if any(part.startswith(".") for part in parts):
        return None
    name = parts[-1]
    if name.endswith("~") or Path(name).suffix.lower() in TEMP_SUFFIXES:
        return None
    if parts[0] != "output":
        return None
    return "/".join(parts)


def list_output_files(book: Book | Path, limit: int = 200) -> list[dict]:
    """Files in output/, newest first. Skips dot-folders (like .grok-cache) and temp files."""
    base = book.base if hasattr(book, "base") else Path(book)
    root = base / "output"
    if not root.is_dir():
        return []
    rows = []
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        rel = normalize_output_rel("output/" + "/".join(p.relative_to(root).parts))
        if rel is None:
            continue
        try:
            st = p.stat()
        except OSError:
            continue
        rows.append({"name": Path(rel).name, "rel": rel, "size_bytes": st.st_size, "modified": _iso(st.st_mtime)})
    rows.sort(key=lambda r: r["modified"], reverse=True)
    return rows[:limit]


def _section_key(title: str) -> str | None:
    t = title.lower()
    if "grok checks skipped" in t:
        return None
    pairs = (
        ("timeline", ("timeline continuity",)),
        ("plot", ("plot holes",)),
        ("repeated_words", ("most repeated words",)),
        ("repeated_phrases", ("repeated phrases",)),
        ("aiisms", ("ai-ism", "aiism detector")),
        ("unread", ("could not read",)),
    )
    for key, needles in pairs:
        if any(n in t for n in needles):
            return key
    return None


def _table_rows(body: str) -> int:
    if re.search(r"(?im)^None found\.?\s*$", body):
        return 0
    n = 0
    for line in body.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not cells or re.match(r"^[-: ]+$", "".join(cells)):
            continue
        if cells[0].lower() in {"word", "phrase", "count"}:
            continue
        n += 1
    return n


def _bullet_count(body: str) -> int:
    if re.search(r"(?im)^Nothing flagged\.?\s*$", body):
        return 0
    n = 0
    for line in body.splitlines():
        if re.match(r"^[-*]\s+\S", line):
            n += 1
    return n


def _bullets(body: str, limit: int = 5) -> list[dict]:
    items = []
    if re.search(r"(?im)^Nothing flagged\.?\s*$", body):
        return items
    for line in body.splitlines():
        m = re.match(r"^[-*]\s+\*\*(.+?):\*\*\s*(.*)$", line)
        if m:
            where, text = m.group(1).strip(), m.group(2).strip()
            if text:
                items.append({"where": where, "text": text})
        elif re.match(r"^[-*]\s+\S", line):
            items.append({"where": "", "text": re.sub(r"^[-*]\s+", "", line).strip()})
        else:
            continue
        if len(items) >= limit:
            break
    return items


def parse_review_report(text: str) -> dict:
    """Summarize a draft-review Markdown file. Never raises on odd formatting."""
    counts = {k: 0 for k in REVIEW_COUNTS}
    highlights: list[dict] = []
    if not (text or "").strip():
        return {"counts": counts, "highlights": highlights}
    try:
        parts = re.split(r"(?m)^(##\s+.+)$", text)
        sections: list[tuple[str, str]] = []
        for i in range(1, len(parts), 2):
            title = re.sub(r"^##\s+", "", parts[i]).strip()
            body = parts[i + 1] if i + 1 < len(parts) else ""
            # Do not include ### subsections in a way that breaks counts; body is fine as-is
            key = _section_key(title)
            if key:
                sections.append((key, body))
        for key, body in sections:
            if key == "aiisms":
                m = re.search(r"Total:\s*(\d+)\s*hit", body, re.I)
                counts[key] = int(m.group(1)) if m else _bullet_count(body)
            elif key in ("repeated_words", "repeated_phrases"):
                counts[key] = _table_rows(body)
            else:
                counts[key] = _bullet_count(body)
        for key in ("timeline", "plot"):
            for _, body in ((k, b) for k, b in sections if k == key):
                need = 5 - len(highlights)
                if need <= 0:
                    break
                highlights.extend(_bullets(body, need))
    except Exception:  # noqa: BLE001
        return {"counts": {k: 0 for k in REVIEW_COUNTS}, "highlights": [], "error": "could not read"}
    return {"counts": counts, "highlights": highlights}


def review_summary(book: Book) -> dict | None:
    p = book.base / "output" / "review-report.md"
    if not p.is_file():
        return None
    try:
        st = p.stat()
    except OSError:
        return None
    info = {"rel": "output/review-report.md", "modified": _iso(st.st_mtime)}
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
        info.update(parse_review_report(text))
    except Exception:  # noqa: BLE001
        info["counts"] = {k: 0 for k in REVIEW_COUNTS}
        info["highlights"] = []
        info["error"] = "could not read"
    return info


def _chapter_bands(chapters: list[dict], average: float) -> list[dict]:
    out = []
    for row in chapters:
        item = dict(row)
        words = item.get("words") or 0
        if average and words > average * _BAND_HIGH:
            item["band"] = "high"
        elif average and words < average * _BAND_LOW:
            item["band"] = "low"
        else:
            item["band"] = "avg"
        out.append(item)
    return out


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
    n = len(chapters)
    avg = (total / n) if n else 0.0
    bands = _chapter_bands(chapters, avg)
    try:
        base = book.base.resolve()
    except OSError:
        base = book.base
    for row in bands:
        ext = Path(str(row.get("file") or "")).suffix.lower()
        row["kind"] = "docx" if ext == ".docx" else "text"
        try:
            row["rel"] = (book.chapters_dir / row["file"]).resolve().relative_to(base).as_posix()
        except (OSError, ValueError):
            row["rel"] = str(Path("chapters") / row["file"]).replace("\\", "/")
    out["chapters"] = bands
    out["word_count"] = total
    out["words_average"] = avg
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
                        "messages": [str(f) for f in findings if f.level != "info"][:20],
                        "issues": [{"level": f.level, "msg": f.msg, "fix": f.fix}
                                   for f in findings if f.level != "info"][:20]},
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
    out["output_files"] = list_output_files(book)
    out["review"] = review_summary(book)
    return out
