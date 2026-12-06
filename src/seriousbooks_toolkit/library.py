"""`seriousbooks library <root>`: every toolkit project under a folder, as one sorted list (and JSON).

A project is any folder holding a toolkit config (book.yaml or the other names in config.CONFIG_NAMES).
Folders named output, backups, snapshots, .git, node_modules, .venv or starting with a dot are skipped, and the
walk does not descend into a project. `--exclude PATTERN` (repeatable glob) and a `.seriousbooks-ignore`
marker file in a folder also skip that folder — handy for test copies such as toolkit-test/. Books you
have not turned into projects yet can be listed from an `--also-by` file (or the master folder's
also-by.yaml) with status "not a toolkit project".
"""
from __future__ import annotations

import datetime
import fnmatch
import json
import os
from pathlib import Path

import yaml

from .config import CONFIG_NAMES, ConfigError, load_config
from .status import number_of, project_status, series_of, status_of

SCHEMA = "seriousbooks-library/1"
SKIP_DIRS = {"output", "backups", "snapshots", "node_modules", "__pycache__", "venv", "env"}
NOT_PROJECT = "not a toolkit project"
IGNORE_MARKER = ".seriousbooks-ignore"


def _path_excluded(path: Path, root: Path, patterns: list[str]) -> bool:
    """True when path (relative to root, or any path component) matches a glob in patterns."""
    if not patterns:
        return False
    try:
        rel = path.resolve().relative_to(root.resolve())
    except ValueError:
        rel = path
    rel_s = rel.as_posix()
    for pat in patterns:
        if not pat:
            continue
        if fnmatch.fnmatch(path.name, pat) or fnmatch.fnmatch(rel_s, pat) or fnmatch.fnmatch("/" + rel_s, pat):
            return True
        if any(fnmatch.fnmatch(part, pat) for part in Path(rel_s).parts):
            return True
    return False


def find_projects(root: Path, exclude: list[str] | None = None) -> list[Path]:
    """Config files of every project under root (sorted by path).

    Skips folders listed in SKIP_DIRS, dot-folders, `_master`, anything matching `--exclude`
    globs, and any folder that contains a `.seriousbooks-ignore` marker file.
    """
    found: list[Path] = []
    patterns = list(exclude or [])
    root = Path(root)
    for cur, dirs, files in os.walk(root):
        p = Path(cur)
        if IGNORE_MARKER in files or _path_excluded(p, root, patterns):
            dirs[:] = []
            continue
        keep = []
        for d in sorted(dirs):
            if d in SKIP_DIRS or d.startswith(".") or d == "_master":
                continue
            child = p / d
            if (child / IGNORE_MARKER).is_file() or _path_excluded(child, root, patterns):
                continue
            keep.append(d)
        dirs[:] = keep
        cfg = next((n for n in CONFIG_NAMES if n in files), None)
        if cfg:
            found.append(p / cfg)
            dirs[:] = []
    return found


def _entry(cfg: Path, epubcheck: bool) -> dict:
    try:
        book = load_config(cfg)
        st = project_status(book, epubcheck)
    except Exception as e:  # noqa: BLE001  one broken book must not hide the others
        return {"is_project": True, "title": cfg.parent.name, "subtitle": "", "series": "", "number": None, "author": "",
                "path": str(cfg.parent), "config": str(cfg), "status": "config problem", "chapters": 0, "words": 0,
                "version": None, "build": 0, "last_build": None, "check": {"status": "none", "errors": 0, "warnings": 0, "epubcheck": "not run", "messages": []},
                "serial": None, "master": None, "problem": f"{type(e).__name__}: {e}"}
    lb = st["last_build"]
    if lb:
        k = lb["kdp"]
        check = {"status": k["status"], "errors": k["errors"], "warnings": k["warnings"], "epubcheck": lb["epubcheck"]["status"],
                 "messages": k["messages"] + lb["epubcheck"]["messages"]}
        last = {"file": lb["file"], "built": lb["built"], "edition": lb["edition"], "size_bytes": lb["size_bytes"], "stale": lb["stale"]}
    else:
        check = {"status": "none", "errors": 0, "warnings": 0, "epubcheck": "not run", "messages": []}
        last = None
    return {"is_project": True, "title": st["title"], "subtitle": st["subtitle"], "series": st["series"], "number": st["number"],
            "author": st["author"], "path": st["folder"], "config": str(cfg), "status": st["status"], "chapters": len(st["chapters"]),
            "words": st["word_count"], "version": st["version"], "build": st["build"], "last_build": last, "check": check,
            "serial": st["serial"], "master": st["master"], "problem": None}


def load_also_by_file(path: Path) -> list[dict]:
    from .build import normalize_also_by
    text = Path(path).read_text(encoding="utf-8")
    try:
        raw = json.loads(text) if str(path).lower().endswith(".json") else yaml.safe_load(text)
    except Exception as e:  # noqa: BLE001
        raise ConfigError(f"could not parse {path}: {e}") from e
    return normalize_also_by(raw)


def sort_key(b: dict):
    s = b["series"]
    n = b["number"]
    return (s == "", s.casefold(), n is None, n if n is not None else 0, b.get("_order", 0), b["title"].casefold())



def _bind_also_by(books: list[dict], entries: list[dict]) -> set[int]:
    """Match Also By rows to projects: full title first, then a unique colon-split part.

    A shared subtitle is never used as a key. Returns the indexes of entries that bound to a project
    (those entries do not appear as separate "not a toolkit project" rows). Bound projects borrow
    series/number from the entry when they have none.
    """
    from .build import _title_forms, titles_match, unique_colon_parts

    projects = [b for b in books if b["is_project"]]
    labels = [e["title"] for e in entries] + [b["title"] for b in projects]
    for b in projects:
        if b.get("subtitle"):
            labels.append(f"{b['title']}: {b['subtitle']}")
    unique = unique_colon_parts(labels)
    bound: set[int] = set()
    used: set[int] = set()

    def apply(entry: dict, book: dict) -> None:
        book["series"] = book["series"] or entry.get("series", "")
        if book["number"] is None and entry.get("number"):
            try:
                n = float(entry["number"])
                book["number"] = int(n) if n == int(n) else n
            except ValueError:
                pass

    def exact(entry: dict, book: dict) -> bool:
        return bool(_title_forms(entry["title"], entry.get("subtitle") or "") & _title_forms(book["title"], book.get("subtitle") or ""))

    # Pass 1: full titles only
    for i, e in enumerate(entries):
        hits = [j for j, b in enumerate(projects) if exact(e, b)]
        if len(hits) == 1 or (len(hits) > 1 and all(projects[h] is projects[hits[0]] for h in hits)):
            apply(e, projects[hits[0]])
            bound.add(i)
            used.add(hits[0])
        elif len(hits) > 1:
            # Several projects share this exact full title: bind the first unused one so we don't
            # invent a duplicate "not a project" row, but don't steal siblings via a subtitle later.
            pick = next((j for j in hits if j not in used), hits[0])
            apply(e, projects[pick])
            bound.add(i)
            used.add(pick)

    # Pass 2: unique colon-split parts for whatever is still free
    for i, e in enumerate(entries):
        if i in bound:
            continue
        hits = [j for j, b in enumerate(projects)
                if j not in used and titles_match(e["title"], b["title"], b.get("subtitle") or "", unique)]
        if len(hits) == 1:
            apply(e, projects[hits[0]])
            bound.add(i)
            used.add(hits[0])
    return bound


def scan(root: str | Path, also_by: list[dict] | None = None, epubcheck: bool = False, workers: int = 4,
         exclude: list[str] | None = None) -> dict:
    """The library as a dict (see SCHEMA). `also_by` is a normalised list of {title, series?, number?, status?}."""
    root = Path(root).expanduser().resolve()
    if not root.is_dir():
        raise ConfigError(f"library root not found: {root}")
    cfgs = find_projects(root, exclude)
    if len(cfgs) > 8 and workers > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(workers) as ex:
            books = list(ex.map(lambda c: _entry(c, epubcheck), cfgs))
    else:
        books = [_entry(c, epubcheck) for c in cfgs]
    bound = _bind_also_by(books, also_by or [])
    for i, e in enumerate(also_by or []):
        if i in bound:
            continue
        try:
            num = float(e["number"]) if e.get("number") not in (None, "") else None
            num = int(num) if num is not None and num == int(num) else num
        except ValueError:
            num = None
        books.append({"is_project": False, "title": e["title"], "subtitle": e.get("subtitle", ""), "series": e.get("series", ""),
                      "number": num, "author": e.get("author", ""), "path": None, "config": None, "status": NOT_PROJECT,
                      "listed_status": e.get("status") or None, "chapters": None, "words": None, "version": None, "build": None,
                      "last_build": None, "check": None, "serial": None, "master": None, "problem": None, "_order": i})
    books.sort(key=sort_key)
    for b in books:
        b.pop("_order", None)
    projects = [b for b in books if b["is_project"]]
    by_status: dict[str, int] = {}
    for b in books:
        by_status[b["status"]] = by_status.get(b["status"], 0) + 1
    series = sorted({b["series"] for b in books if b["series"]}, key=str.casefold)
    from .master import find_master
    try:
        m = find_master(root)
    except ConfigError:
        m = None
    return {"schema": SCHEMA, "root": str(root), "generated": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "master": str(m) if m else None,
            "totals": {"books": len(books), "projects": len(projects), "not_projects": len(books) - len(projects),
                       "words": sum(b["words"] or 0 for b in projects), "chapters": sum(b["chapters"] or 0 for b in projects),
                       "by_status": by_status, "series": len(series)},
            "series": series, "books": books}


def render_text(lib: dict) -> str:
    t = lib["totals"]
    lines = [f"Library: {lib['root']}", f"{t['books']} books ({t['projects']} projects, {t['not_projects']} not yet), {t['words']:,} words"
             + (f"; master folder {lib['master']}" if lib["master"] else ""), ""]
    cur = object()
    for b in lib["books"]:
        if b["series"] != cur:
            cur = b["series"]
            lines.append(f"== {cur or 'No series'} ==")
        n = "" if b["number"] is None else f"{b['number']}. "
        if b["is_project"]:
            chk = b["check"]["status"]
            lb = b["last_build"]
            lines.append(f"  {n}{b['title']}  [{b['status']}]  {b['chapters']} ch, {b['words']:,} words, "
                         + (f"built {lb['built'][:16].replace('T', ' ')} ({lb['edition']}), check {chk}" if lb else "not built")
                         + (f"  PROBLEM: {b['problem']}" if b["problem"] else ""))
        else:
            lines.append(f"  {n}{b['title']}  [{b['status']}]")
    return "\n".join(lines)
