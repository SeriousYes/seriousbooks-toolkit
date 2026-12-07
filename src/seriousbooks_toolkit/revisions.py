"""Revision history: snapshots with per-file hashes and word counts, diffs, restore. Git is used when present.

Every revision is stored by the built-in store (snapshots/rev-NNNN.json + snapshots/objects/<hash>), so history,
diff and restore work without git. When git is installed the project is also committed to a git repo
(auto-initialised) with the same message, and the commit id is recorded in the manifest.
"""
from __future__ import annotations

import datetime
import difflib
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .config import Book, ConfigError
from .convert import load_chapter

SKIP_DIRS = {"output", "backups", "snapshots", ".git", ".venv", "venv", "__pycache__", "node_modules", ".pytest_cache"}
SKIP_FILES = {".seriousbooks-state.json", ".env"}
MAX_BYTES = 25 * 1024 * 1024
TEXT_EXT = (".md", ".markdown", ".txt", ".docx", ".yaml", ".yml", ".toml")


def sdir(book: Book) -> Path:
    return book.base / "snapshots"


def tracked_files(book: Book) -> list[Path]:
    out = []
    for root, dirs, files in os.walk(book.base):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.endswith(".egg-info")]
        for f in files:
            p = Path(root) / f
            if f in SKIP_FILES or f.endswith((".pyc", ".env")) or p.stat().st_size > MAX_BYTES:
                continue
            out.append(p)
    return sorted(out)


def _hash(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _text_of(name: str, data: bytes) -> str:
    if name.lower().endswith(".docx"):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.docx"
            p.write_bytes(data)
            c = load_chapter(p)
            return c.title + "\n\n" + re.sub(r"\n{3,}", "\n\n", re.sub(r"</p>", "\n\n", re.sub(r"<(?!/p)[^>]+>", "", c.body)))
    return data.decode("utf-8", "replace")


def _words(name: str, data: bytes, scene_break: str = "* * *") -> int:
    from .wordcount import source_words
    return source_words(name, data, scene_break)


def _chapter_rel(book: Book) -> str:
    try:
        return book.chapters_dir.relative_to(book.base).as_posix()
    except ValueError:
        return "chapters"


# ---- store --------------------------------------------------------------------
def revisions(book: Book) -> list[dict]:
    d = sdir(book)
    return [json.loads(p.read_text()) for p in sorted(d.glob("rev-*.json"))] if d.is_dir() else []


def get_rev(book: Book, ref) -> dict:
    revs = revisions(book)
    if not revs:
        raise ConfigError("no revisions yet; run `seriousbooks snapshot` first")
    s = str(ref).lower()
    if s in ("head", "latest", "last"):
        return revs[-1]
    if s in ("prev", "previous"):
        return revs[-2] if len(revs) > 1 else revs[-1]
    n = int(s.lstrip("r").lstrip("#") or 0)
    for r in revs:
        if r["id"] == n:
            return r
    raise ConfigError(f"no revision {ref}; known: {', '.join('r%d' % r['id'] for r in revs)}")


def blob(book: Book, h: str) -> bytes:
    return (sdir(book) / "objects" / h[:2] / h).read_bytes()


def snapshot(book: Book, message: str = "", version: str = "", build: int = 0, git: bool = True) -> dict:
    d = sdir(book)
    (d / "objects").mkdir(parents=True, exist_ok=True)
    files, words = {}, {}
    chap_rel = _chapter_rel(book)
    from .wordcount import book_files
    counted = {f.resolve() for f in book_files(book)}  # same files the build and status count
    for p in tracked_files(book):
        data = p.read_bytes()
        h = _hash(data)
        o = d / "objects" / h[:2] / h
        if not o.exists():
            o.parent.mkdir(exist_ok=True)
            o.write_bytes(data)
        rel = p.relative_to(book.base).as_posix()
        files[rel] = h
        if rel.startswith(chap_rel + "/") and p.resolve() in counted:
            words[rel] = _words(rel, data, book.scene_break)
    revs = revisions(book)
    rid = (revs[-1]["id"] + 1) if revs else 1
    rev = {"id": rid, "time": datetime.datetime.now().isoformat(timespec="seconds"), "version": version, "build": build,
           "message": message or "Manual snapshot", "files": files, "words": words, "total_words": sum(words.values()), "git": ""}
    if git:
        rev["git"] = git_commit(book, f"r{rid}: {rev['message']}")
    (d / f"rev-{rid:04d}.json").write_text(json.dumps(rev, indent=1) + "\n", encoding="utf-8")
    return rev


# ---- git (optional mirror) ------------------------------------------------------
def _git(book: Book, *a):
    return subprocess.run(["git", "-C", str(book.base), "-c", "user.name=seriousbooks", "-c", "user.email=seriousbooks@localhost", *a],
                          capture_output=True, text=True)


def git_ready(book: Book) -> bool:
    if not shutil.which("git"):
        return False
    if (book.base / ".git").exists():
        return True
    inside = _git(book, "rev-parse", "--is-inside-work-tree")
    if inside.returncode == 0:
        return False  # inside someone else's repo: do not touch it
    return _git(book, "init", "-q").returncode == 0


def git_commit(book: Book, message: str) -> str:
    if not git_ready(book):
        return ""
    gi = book.base / ".gitignore"
    have = gi.read_text() if gi.exists() else ""
    add = [x for x in ("output/", "backups/", "snapshots/", ".seriousbooks-state.json", ".env") if x not in have.splitlines()]
    if add:
        gi.write_text(have + ("" if have.endswith("\n") or not have else "\n") + "\n".join(add) + "\n")
    _git(book, "add", "-A")
    _git(book, "commit", "-q", "--allow-empty", "-m", message)
    r = _git(book, "rev-parse", "--short", "HEAD")
    return r.stdout.strip() if r.returncode == 0 else ""


def git_tag(book: Book, tag: str) -> str:
    if not git_ready(book):
        return "git not available; tag skipped"
    r = _git(book, "tag", "-f", tag)
    return f"git: tagged {tag}" if r.returncode == 0 else f"git tag failed: {r.stderr.strip()}"


# ---- reports --------------------------------------------------------------------
def history_report(book: Book) -> str:
    revs = revisions(book)
    if not revs:
        return "No revisions yet. Run `seriousbooks snapshot book.yaml -m \"message\"`.\n"
    out = ["# Revision history", "", "| Rev | Date | Version | Build | Words | Change | Message | Git |", "|---|---|---|---|---|---|---|---|"]
    prev = 0
    for r in revs:
        delta = r["total_words"] - prev
        out.append(f"| r{r['id']} | {r['time'].replace('T', ' ')} | {r['version'] or '-'} | {r['build'] or '-'} | {r['total_words']:,} | "
                   f"{delta:+,} | {r['message']} | {r['git'] or '-'} |")
        prev = r["total_words"]
    return "\n".join(out) + "\n"


def _worddiff(a: str, b: str, md: bool = True) -> tuple[str, int, int]:
    ta, tb = re.findall(r"\S+", a), re.findall(r"\S+", b)
    sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
    parts, add, rem = [], 0, 0
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            seg = ta[i1:i2]
            parts.append(" ".join(seg) if len(seg) <= 24 else " ".join(seg[:10]) + " ... " + " ".join(seg[-10:]))
        else:
            if i2 > i1:
                rem += i2 - i1
                t = " ".join(ta[i1:i2])
                parts.append(f"~~{t}~~" if md else f"<del>{html.escape(t)}</del>")
            if j2 > j1:
                add += j2 - j1
                t = " ".join(tb[j1:j2])
                parts.append(f"**{t}**" if md else f"<ins>{html.escape(t)}</ins>")
    return " ".join(parts), add, rem


_LIST_SHORT = 6000


def _seg(kind, text):
    return {"kind": kind, "text": text}


def _worddiff_segments(ta: list[str], tb: list[str]) -> tuple[list[dict], int, int]:
    """Word-level diff as plain segments (kind: same | del | add), for the GUI to render."""
    sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
    segs, add, rem = [], 0, 0
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            seg = ta[i1:i2]
            segs.append(_seg("same", " ".join(seg) if len(seg) <= 24 else " ".join(seg[:10]) + " ... " + " ".join(seg[-10:])))
        else:
            if i2 > i1:
                rem += i2 - i1
                segs.append(_seg("del", " ".join(ta[i1:i2])))
            if j2 > j1:
                add += j2 - j1
                segs.append(_seg("add", " ".join(tb[j1:j2])))
    return segs, add, rem


def diff_data(book: Book, a_ref="prev", b_ref="head", file: str | None = None) -> dict:
    """Like diff_report, but as data for the GUI: files table plus word-level segments per file."""
    A = get_rev(book, a_ref)
    if str(b_ref).lower() in ("working", "now"):
        B = {"id": "working", "time": "now", "message": "working copy", "files": {}}
        for p in tracked_files(book):
            data = p.read_bytes()
            rel = p.relative_to(book.base).as_posix()
            B["files"][rel] = _hash(data)
            (sdir(book) / "objects" / B["files"][rel][:2]).mkdir(parents=True, exist_ok=True)
            o = sdir(book) / "objects" / B["files"][rel][:2] / B["files"][rel]
            if not o.exists():
                o.write_bytes(data)
    else:
        B = get_rev(book, b_ref)
    files = []
    for n in sorted(set(A["files"]) | set(B["files"])):
        ha, hb = A["files"].get(n), B["files"].get(n)
        if ha == hb or (file and file not in n):
            continue
        status = "added" if ha is None else "removed" if hb is None else "changed"
        ta = _text_of(n, blob(book, ha)) if ha and n.lower().endswith(TEXT_EXT) else ""
        tb = _text_of(n, blob(book, hb)) if hb and n.lower().endswith(TEXT_EXT) else ""
        wa, wb = len(ta.split()), len(tb.split())
        segs, add, rem, ud = [], 0, 0, []
        if n.lower().endswith(TEXT_EXT) and (ta or tb):
            segs, add, rem = _worddiff_segments(ta.split(), tb.split())
            ud = list(difflib.unified_diff(ta.splitlines(), tb.splitlines(), f"r{A['id']}/{n}", f"{B['id']}/{n}", lineterm="", n=1))
        files.append({"file": n, "status": status, "before": wa, "after": wb, "change": wb - wa,
                      "added": add, "removed": rem, "segments": segs, "line_diff": ud[:200], "has_text": bool(segs or ud)})
    bid = f"r{B['id']}" if B["id"] != "working" else "working copy"
    return {"title": f"r{A['id']} to {bid}",
            "from": {"id": f"r{A['id']}", "time": A["time"], "message": A["message"]},
            "to": {"id": bid, "time": B["time"], "message": B["message"]},
            "files": files, "summary": f"{len(files)} file(s) differ."}


def history_rows(book: Book) -> list[dict]:
    """The revision history as data (newest first), for the GUI table."""
    out, prev = [], 0
    for r in revisions(book):
        out.append({"rev": f"r{r['id']}", "id": r["id"], "date": r["time"].replace("T", " "), "version": r["version"] or "",
                    "build": r["build"] or "", "words": r["total_words"], "change": r["total_words"] - prev,
                    "message": r["message"], "git": r["git"] or ""})
        prev = r["total_words"]
    return list(reversed(out))


def diff_report(book: Book, a_ref="prev", b_ref="head", fmt: str = "md", file: str | None = None) -> str:
    A = get_rev(book, a_ref)
    if str(b_ref).lower() in ("working", "now"):
        B = {"id": "working", "time": "now", "message": "working copy", "files": {}, "words": {}}
        for p in tracked_files(book):
            data = p.read_bytes()
            rel = p.relative_to(book.base).as_posix()
            B["files"][rel] = _hash(data)
            (sdir(book) / "objects" / B["files"][rel][:2]).mkdir(parents=True, exist_ok=True)
            o = sdir(book) / "objects" / B["files"][rel][:2] / B["files"][rel]
            if not o.exists():
                o.write_bytes(data)
    else:
        B = get_rev(book, b_ref)
    chap = _chapter_rel(book) + "/"
    names = sorted(set(A["files"]) | set(B["files"]))
    rows, details = [], []
    for n in names:
        ha, hb = A["files"].get(n), B["files"].get(n)
        if ha == hb or (file and file not in n):
            continue
        status = "added" if ha is None else "removed" if hb is None else "changed"
        ta = _text_of(n, blob(book, ha)) if ha and n.lower().endswith(TEXT_EXT) else ""
        tb = _text_of(n, blob(book, hb)) if hb and n.lower().endswith(TEXT_EXT) else ""
        wa, wb = len(ta.split()), len(tb.split())
        rows.append((n, status, wa, wb))
        if n.lower().endswith(TEXT_EXT) and (ta or tb):
            wd, add, rem = _worddiff(ta, tb, fmt == "md")
            ud = list(difflib.unified_diff(ta.splitlines(), tb.splitlines(), f"r{A['id']}/{n}", f"{B['id']}/{n}", lineterm="", n=1))
            details.append((n, status, add, rem, wd, ud))
    title = f"r{A['id']} to {'r' + str(B['id']) if B['id'] != 'working' else 'working copy'}"
    ch_a = sum(w for n, w in A["words"].items())
    summary = f"{len(rows)} file(s) differ. "
    if fmt == "md":
        out = [f"# Diff {title}", "", f"- From: r{A['id']} ({A['time']}) {A['message']}", f"- To: {B['id']} ({B['time']}) {B['message']}", f"- {summary}", "",
               "## Files", "", "| File | Status | Words before | Words after | Change |", "|---|---|---|---|---|"]
        out += [f"| {n} | {s} | {wa:,} | {wb:,} | {wb - wa:+,} |" for n, s, wa, wb in rows]
        out += ["", "## Changes (word level)", "", "Removed words are ~~struck through~~, added words are **bold**.", ""]
        for n, s, add, rem, wd, ud in details:
            out += [f"### {n} ({s}, +{add} / -{rem} words)", "", wd[:6000], "", "<details><summary>Line diff</summary>", "", "```diff"] + ud[:200] + ["```", "", "</details>", ""]
        return "\n".join(out) + "\n"
    body = [f"<h1>Diff {html.escape(title)}</h1><p>{html.escape(summary)}</p><table border='1' cellpadding='4' style='border-collapse:collapse'>"
            "<tr><th>File</th><th>Status</th><th>Before</th><th>After</th><th>Change</th></tr>"]
    body += [f"<tr><td>{html.escape(n)}</td><td>{s}</td><td>{wa:,}</td><td>{wb:,}</td><td>{wb - wa:+,}</td></tr>" for n, s, wa, wb in rows]
    body.append("</table>")
    for n, s, add, rem, wd, ud in details:
        body.append(f"<h2>{html.escape(n)} <small>({s}, +{add} / -{rem} words)</small></h2><p>{wd[:8000]}</p>"
                    f"<details><summary>Line diff</summary><pre>{html.escape(chr(10).join(ud[:200]))}</pre></details>")
    return ("<!doctype html><meta charset='utf-8'><style>ins{background:#cfc;text-decoration:none}del{background:#fcc}"
            "body{font-family:sans-serif;max-width:60em;margin:2em auto}</style>" + "".join(body))


def restore(book: Book, ref, file: str | None = None) -> tuple[dict, dict]:
    """Restore one file (path or unique substring) or the whole project. Takes a safety snapshot first."""
    target = get_rev(book, ref)
    safety = snapshot(book, f"Safety snapshot before restoring r{target['id']}" + (f" ({file})" if file else ""))
    if file:
        match = [n for n in target["files"] if n == file or file in n]
        if len(match) != 1:
            raise ConfigError(f"'{file}' matches {len(match)} files in r{target['id']}: {', '.join(match[:5]) or 'none'}")
        names = match
    else:
        names = list(target["files"])
        current = {p.relative_to(book.base).as_posix() for p in tracked_files(book)}
        for n in current - set(names):  # files that did not exist back then
            (book.base / n).unlink()
    for n in names:
        dst = book.base / n
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(blob(book, target["files"][n]))
    return target, safety
