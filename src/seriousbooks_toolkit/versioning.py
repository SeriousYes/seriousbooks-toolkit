"""Book version, auto-incrementing build numbers, and changelog (revisions/git live in revisions.py)."""
from __future__ import annotations

import datetime
import json
import re
from pathlib import Path

from .config import Book, ConfigError

STATE = ".seriousbooks-state.json"
LEVELS = ("major", "minor", "patch")


def book_version(book: Book) -> str:
    return str(book.data.get("version") or "")


def set_state(book: Book, **kv) -> None:
    p = book.base / STATE
    state = json.loads(p.read_text()) if p.is_file() else {}
    state.update(kv)
    p.write_text(json.dumps(state, indent=1) + "\n")


def get_state(book: Book) -> dict:
    p = book.base / STATE
    return json.loads(p.read_text()) if p.is_file() else {}


def next_build(book: Book) -> int:
    """Increment and persist the build counter (stored next to book.yaml)."""
    p = book.base / STATE
    state = json.loads(p.read_text()) if p.is_file() else {}
    state["build"] = int(state.get("build", 0)) + 1
    p.write_text(json.dumps(state, indent=1) + "\n")
    return state["build"]


def version_label(book: Book, build: int) -> str:
    return f"{book_version(book)}_b{build}"


def changelog_entry(book: Book, build: int, edition: str, out: Path, chapters: int, words: int, notes: list[str]) -> Path:
    p = book.base / "CHANGELOG.md"
    head = f"# Changelog: {book.title}\n\nOne entry per build, newest first.\n\n"
    old = p.read_text(encoding="utf-8") if p.is_file() else head
    if not old.startswith("# Changelog"):
        old = head + old
    entry = (f"## v{book_version(book)} build {build} ({edition}), "
             f"{datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
             f"- Output: `{out.name}`\n- {chapters} chapters, about {words:,} words\n"
             + "".join(f"- {n}\n" for n in notes) + "\n")
    marker = old.index("\n\n", old.index("One entry per build")) + 2 if "One entry per build" in old else len(old)
    p.write_text(old[:marker] + entry + old[marker:], encoding="utf-8")
    return p


def bump(config_path: str | Path, level: str) -> str:
    """Rewrite `version:` in a YAML config, keeping comments. Adds it if missing."""
    if level not in LEVELS:
        raise ConfigError(f"bump level must be one of {', '.join(LEVELS)}")
    from .config import resolve_config
    p = resolve_config(config_path)
    if p.suffix == ".toml":
        raise ConfigError("bump supports YAML configs only; edit version in your TOML by hand")
    text = p.read_text(encoding="utf-8")
    m = re.search(r"(?m)^version:\s*['\"]?(\d+)\.(\d+)\.(\d+)['\"]?\s*(#.*)?$", text)
    if m:
        a, b, c = (int(x) for x in m.groups()[:3])
    else:
        a, b, c = 0, 1, 0
    a, b, c = {"major": (a + 1, 0, 0), "minor": (a, b + 1, 0), "patch": (a, b, c + 1)}[level]
    new = f"{a}.{b}.{c}"
    line = f"version: {new}"
    if m:
        text = text[:m.start()] + line + (f"  {m.group(4)}" if m.group(4) else "") + text[m.end():]
    else:
        text = line + "\n" + text
    p.write_text(text, encoding="utf-8")
    return new
