"""Book version, auto-incrementing build numbers, changelog and optional git snapshot."""
from __future__ import annotations

import datetime
import json
import re
import subprocess
from pathlib import Path

from .config import Book, ConfigError

STATE = ".epubbuilder-state.json"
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


def git_snapshot(book: Book, tag: str) -> str:
    """Commit the project and tag it (local only; never pushes). Returns a status line."""
    def git(*a):
        return subprocess.run(["git", "-C", str(book.base), *a], capture_output=True, text=True)
    if git("rev-parse", "--is-inside-work-tree").returncode != 0:
        return "not a git repository; snapshot skipped (run `git init` in the book folder first)"
    git("add", "-A", ".", ":!output", ":!backups")
    c = git("-c", "user.name=epubbuilder", "-c", "user.email=epubbuilder@localhost", "commit", "-m", f"Build {tag}")
    t = git("tag", "-f", tag)
    return f"git: {'committed' if c.returncode == 0 else 'nothing new to commit'}, tagged {tag}" if t.returncode == 0 \
        else f"git tag failed: {t.stderr.strip()}"


def bump(config_path: str | Path, level: str) -> str:
    """Rewrite `version:` in a YAML config, keeping comments. Adds it if missing."""
    if level not in LEVELS:
        raise ConfigError(f"bump level must be one of {', '.join(LEVELS)}")
    p = Path(config_path)
    if p.suffix == ".toml":
        raise ConfigError("bump supports YAML configs only; edit version in your TOML by hand")
    text = p.read_text(encoding="utf-8")
    m = re.search(r"(?m)^version:\s*['\"]?(\d+)\.(\d+)\.(\d+)['\"]?\s*(#.*)?$", text)
    if m:
        a, b, c = (int(x) for x in m.groups()[:3])
    else:
        a, b, c = 0, 1, 0
    a, b, c = {"major": (a + 1, 0, 0), "minor": (a, b + 1, 0), "patch": (a, b, c + 1)}[level] if m else (a, b, c)
    new = f"{a}.{b}.{c}"
    line = f"version: {new}"
    if m:
        text = text[:m.start()] + line + (f"  {m.group(4)}" if m.group(4) else "") + text[m.end():]
    else:
        text = line + "\n" + text
    p.write_text(text, encoding="utf-8")
    return new
