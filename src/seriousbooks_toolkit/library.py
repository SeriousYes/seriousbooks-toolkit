"""`seriousbooks library <root>`: every toolkit project under a folder, as one sorted list (and JSON).

A project is any folder holding a toolkit config (book.yaml or the other names in config.CONFIG_NAMES).
Folders named output, backups, snapshots, .git, node_modules, .venv or starting with a dot are skipped, and the
walk does not descend into a project. Books you have not turned into projects yet can be listed from an
`--also-by` file (or the master folder's also-by.yaml) with status "not a toolkit project".
"""
from __future__ import annotations

import datetime
import json
import os
from pathlib import Path

import yaml

from .config import CONFIG_NAMES, ConfigError, load_config
from .status import number_of, project_status, series_of, status_of

SCHEMA = "seriousbooks-library/1"
SKIP_DIRS = {"output", "backups", "snapshots", "node_modules", "__pycache__", "venv", "env"}
NOT_PROJECT = "not a toolkit project"


def find_projects(root: Path) -> list[Path]:
    """Config files of every project under root (sorted by path)."""
    found: list[Path] = []
    for cur, dirs, files in os.walk(root):
        cfg = next((n for n in CONFIG_NAMES if n in files), None)
        if cfg:
            found.append(Path(cur) / cfg)
            dirs[:] = []
            continue
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".") and d != "_master")
    return found


def _norm_title(s: str) -> set[str]:
    from .build import _title_keys
    return _title_keys(s)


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


def scan(root: str | Path, also_by: list[dict] | None = None, epubcheck: bool = False, workers: int = 4) -> dict:
    """The library as a dict (see SCHEMA). `also_by` is a normalised list of {title, series?, number?, status?}."""
    root = Path(root).expanduser().resolve()
    if not root.is_dir():
        raise ConfigError(f"library root not found: {root}")
    cfgs = find_projects(root)
    if len(cfgs) > 8 and workers > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(workers) as ex:
            books = list(ex.map(lambda c: _entry(c, epubcheck), cfgs))
    else:
        books = [_entry(c, epubcheck) for c in cfgs]
    for i, e in enumerate(also_by or []):
        match = next((b for b in books if b["is_project"] and _norm_title(b["title"]) & _norm_title(e["title"])), None)
        if match:  # the project wins; borrow series/number the project does not state
            match["series"] = match["series"] or e.get("series", "")
            if match["number"] is None and e.get("number"):
                try:
                    match["number"] = float(e["number"]) if float(e["number"]) != int(float(e["number"])) else int(float(e["number"]))
                except ValueError:
                    pass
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
