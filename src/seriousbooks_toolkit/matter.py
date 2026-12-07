"""Front and back matter: where each page's words come from, and how to make a page editable.

Each page (copyright, dedication, about the author, ...) is built from one of these, first match wins:
a file named in ``sections.<id>.file`` of book.yaml, words written in book.yaml, a master page,
a file in the book's front/ or back/ folder, or a master page named after the section. Some pages
are generated from other settings (Contents, Also By, the title page). ``describe`` says which, and
``create_from_default`` writes the current words to a file in the book and points book.yaml at it, so the
file can be edited in the toolkit and the build uses it. ``save_to_master`` stores a page once for all books.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

from .config import Book, ConfigError

FRONT = {"praise", "title_page", "copyright", "ai_disclosure", "dedication", "epigraph", "contents", "foreword", "preface", "maps"}
LABELS = {
    "praise": "Praise", "title_page": "Title page", "copyright": "Copyright", "ai_disclosure": "AI usage", "dedication": "Dedication",
    "epigraph": "Epigraph", "contents": "Contents", "foreword": "Foreword", "preface": "Preface", "maps": "Maps",
    "afterword": "Afterword", "authors_note": "Author's note", "acknowledgments": "Acknowledgments",
    "dramatis_personae": "Dramatis personae", "glossary": "Glossary", "about_author": "About the author", "also_by": "Also by",
    "sneak_peek": "Sneak peek", "author_links": "Author links", "world_bible": "World bible", "outline": "Outline",
    "questions": "Questions and open issues", "author_dramatis": "Author's dramatis personae", "build_outs": "Build-outs",
}
# pages the build can read from a file (text sections, plus these four)
FILE_CAPABLE = {"dedication", "epigraph", "foreword", "preface", "afterword", "authors_note", "acknowledgments", "about_author",
                "sneak_peek", "dramatis_personae", "glossary", "copyright"}
# generated from settings: (where the words come from, link target: a field id on Book settings, or "master")
GENERATED = {
    "title_page": ("generated from book.yaml: title, subtitle, author", "title"),
    "contents": ("generated from your chapter titles (nothing to edit)", None),
    "praise": ("generated from book.yaml: praise (quotes)", None),
    "ai_disclosure": ("generated from book.yaml: ai_disclosure", "ai_level"),
    "maps": ("generated from book.yaml: maps", None),
    "also_by": ("generated from the master Also By list (also-by.yaml), or book.yaml: also_by", "master"),
    "author_links": ("generated from book.yaml: author_links and newsletter_url, or the Author section of Master settings", "master"),
}


def _dir(book: Book, sid: str) -> str:
    return "front" if sid in FRONT else "back"


def _slug(sid: str) -> str:
    return sid.replace("_", "-")


def _rel(book: Book, p: Path) -> str:
    return p.resolve().relative_to(book.base.resolve()).as_posix()


def _inside(book: Book, p: Path) -> bool:
    return book.base.resolve() in p.resolve().parents


def _master_page(book: Book, sid: str, spec: dict) -> Path | None:
    from .master import find_page
    from .build import PAGE_ALIASES
    if spec.get("page"):
        return find_page(book.master_dir, str(spec["page"]))
    for name in (sid, *PAGE_ALIASES.get(sid, ())):
        f = find_page(book.master_dir, name)
        if f:
            return f
    return None


def _matter_file(book: Book, sid: str) -> Path | None:
    from .convert import find_one
    for d in book.matter_dirs:
        if d.is_dir() and (f := find_one(d, _slug(sid)) or find_one(d, sid)):
            return f
    return None


def describe(book: Book) -> dict:
    """{sid: {label, kind, path, where, editable, can_create, can_master, link}} for every front/back matter page."""
    from .build import DEFAULT_ORDER, REFERENCE
    raw = book.raw or {}
    out: dict = {}
    for sid in DEFAULT_ORDER:
        if sid in ("chapters", "cover"):
            continue
        spec = book.spec(sid)
        info = {"sid": sid, "label": LABELS.get(sid, sid.replace("_", " ")), "kind": "none", "path": "", "where": "", "editable": False,
                "can_create": sid in FILE_CAPABLE, "can_master": sid in FILE_CAPABLE, "link": None}
        out[sid] = info
        if sid in REFERENCE:
            d = book.reference_dir
            f = None
            from .convert import find_one
            if spec.get("file"):
                f = book.base / spec["file"]
            elif d.is_dir():
                f = find_one(d, _slug(sid)) or find_one(d, sid)
            folder = next((d / n for n in (sid, _slug(sid)) if d.is_dir() and (d / n).is_dir()), None)
            info["can_create"] = info["can_master"] = False
            if f and f.is_file():
                info.update(kind="file", path=_rel(book, f), where="file in your book", editable=f.suffix.lower() in (".md", ".txt", ".markdown"))
            elif folder:
                info.update(kind="folder", path=_rel(book, folder) + "/", where="a folder of documents in your book (one page per file)")
            else:
                info.update(where="no file yet (author edition only): put it in reference/")
            continue
        if sid in GENERATED:
            info.update(kind="generated", where=GENERATED[sid][0], link=GENERATED[sid][1])
            info["can_create"] = info["can_master"] = False
            continue
        # pages the build can read from a file
        if spec.get("file"):
            f = book.base / str(spec["file"])
            info.update(kind="file", path=str(spec["file"]).replace("\\", "/"), where="file named in book.yaml (sections." + sid + ".file)",
                        editable=f.is_file() and _inside(book, f) and f.suffix.lower() in (".md", ".txt", ".markdown"))
            if not f.is_file():
                info["where"] += ": the file was not found"
            info["can_create"] = False
            continue
        items_sid = sid in ("dramatis_personae", "glossary") and spec.get("items")
        if sid == "copyright":
            info.update(kind="config", where="generated from book.yaml: copyright (and Master settings > Copyright)", link="holder")
        elif items_sid:
            src = "book.yaml" if sid in raw else "your master defaults"
            info.update(kind="config", where=f"generated from {src}: {sid}", link=None)
        elif spec.get("text") or (sid == "epigraph" and spec.get("quote")):
            src = "book.yaml" if sid in raw else "your master defaults (defaults.yaml)"
            info.update(kind="config", where=f"generated from {src}: {sid}", link=sid if sid in ("dedication", "about_author") else None)
        elif spec.get("page"):
            f = _master_page(book, sid, spec)
            info.update(kind="master", path=str(f) if f else "", where="master page " + str(spec["page"]), link="master")
            info["can_create"] = bool(f)
        elif (f := _matter_file(book, sid)):
            info.update(kind="file", path=_rel(book, f), where="file in your book", editable=f.suffix.lower() in (".md", ".txt", ".markdown"))
            info["can_create"] = False
        elif (f := _master_page(book, sid, spec)):
            info.update(kind="master", path=str(f), where="master page (used by all your books)", link="master")
        else:
            info.update(kind="none", where="no content yet")
        if info["kind"] != "none" and sid in FILE_CAPABLE:
            info["can_master"] = True
    return out


def matter_files(book: Book) -> set[Path]:
    """Editable page files inside the book (for the in-app editor)."""
    files: set[Path] = set()
    for sid, i in describe(book).items():
        if i["kind"] == "file" and i["path"] and i["editable"]:
            files.add((book.base / i["path"]).resolve())
    return files


def _plain(h: str) -> str:
    h = re.sub(r"</p>\s*", "\n\n", re.sub(r"<br\s*/?>", "\n", h))
    return html.unescape(re.sub(r"<[^>]+>", "", h)).strip()


def default_text(book: Book, sid: str) -> str:
    """The words this page has right now, as Markdown the author can edit."""
    spec = book.spec(sid)
    if sid == "copyright":
        from .build import Builder
        pages = Builder(book).build_section("copyright", spec)
        body = pages[0].body if pages else ""
        body = re.sub(r"<h1[^>]*>.*?</h1>|<p class=\"cr-(?:book|author)\">.*?</p>", "", body, flags=re.S)
        return _plain(body) + "\n"
    if sid == "epigraph" and isinstance(book.data.get("epigraph"), dict) and book.data["epigraph"].get("quote"):
        e = book.data["epigraph"]
        return str(e["quote"]).strip() + (f"\n\n-- {e['attribution']}" if e.get("attribution") else "") + "\n"
    if sid == "dramatis_personae" and spec.get("items"):
        rows = []
        for it in spec["items"]:
            n, d = (it, "") if isinstance(it, str) else (str(it.get("name")), str(it.get("description") or ""))
            rows.append(f"**{n}**" + (f": {d}" if d else ""))
        return "\n\n".join(rows) + "\n"
    if sid == "glossary" and spec.get("items"):
        rows = [f"**{i['term']}**: {i.get('definition', '')}".rstrip(": ") for i in spec["items"] if isinstance(i, dict) and i.get("term")]
        return "\n\n".join(rows) + "\n"
    if spec.get("text"):
        return str(spec["text"]).strip() + "\n"
    f = _matter_file(book, sid) or _master_page(book, sid, spec)
    if f and f.suffix.lower() in (".md", ".txt", ".markdown"):
        return f.read_text(encoding="utf-8").strip() + "\n"
    return f"Write your {LABELS.get(sid, sid).lower()} here.\n"


def _set_file(book: Book, sid: str, rel: str) -> None:
    from .gui import read_settings, write_settings
    data = read_settings(book.base)
    secs = data.get("sections")
    secs = dict(secs) if isinstance(secs, dict) else {}
    cur = secs.get(sid)
    if isinstance(cur, dict):
        cur = dict(cur)
    elif isinstance(cur, bool):
        cur = {"enabled": cur}
    else:
        cur = {}
    cur["file"] = rel
    secs[sid] = cur
    data["sections"] = secs
    write_settings(book.base, data)


def create_from_default(book: Book, sid: str) -> str:
    """Write the page's current words to front/ or back/ and point book.yaml at the file. Returns its path in the book."""
    info = describe(book).get(sid)
    if not info or sid not in FILE_CAPABLE:
        raise ConfigError("That page is generated from other settings, so it has no file to create.")
    if info["kind"] == "file":
        return info["path"]
    folder = book.base / _dir(book, sid)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{_slug(sid)}.md"
    if target.exists():
        raise ConfigError(f"{_rel(book, target)} already exists; use Edit on it, or name it in book.yaml (sections.{sid}.file).")
    target.write_text(default_text(book, sid), encoding="utf-8")
    rel = _rel(book, target)
    _set_file(book, sid, rel)
    return rel


def save_to_master(book: Book, sid: str) -> str:
    """Store this page once, in the master folder, so every book uses it (a book's own file still wins)."""
    from . import gui
    if sid not in FILE_CAPABLE:
        raise ConfigError("That page is generated from other settings; set it in Master settings instead.")
    master = book.master_dir or gui.master_dir_for("")
    if not master:
        raise ConfigError("There is no master folder yet. Open Master settings to create one.")
    info = describe(book).get(sid) or {}
    text = default_text(book, sid)
    if info.get("kind") == "file" and info.get("editable"):
        text = (book.base / info["path"]).read_text(encoding="utf-8")
    if sid == "copyright":
        target = master / "copyright.md"
    else:
        from .build import PAGE_ALIASES
        target = master / "pages" / f"{(PAGE_ALIASES.get(sid) or (_slug(sid),))[0]}.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.with_name(target.name + ".bak").write_text(target.read_text(encoding="utf-8"), encoding="utf-8")
    target.write_text(text.strip() + "\n", encoding="utf-8")
    return str(target)
