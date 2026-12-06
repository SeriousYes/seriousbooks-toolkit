"""First-run New book wizard: scan chapters, write a project, copy files (never move them)."""
from __future__ import annotations

import shutil
from pathlib import Path

import yaml

from .config import ConfigError
from .convert import EXTS, find_files, load_chapter
from .profile import book_slug, toolkit_home
from .wordcount import chapter_words

# Plain one-liners for the wizard's On/Off matter list (non-expert authors).
SECTION_BLURBS = {
    "praise": "Quotes from early readers or reviews, at the front of the book.",
    "title_page": "The title and author at the start of the book.",
    "copyright": "The copyright page. Wording comes from your master folder.",
    "ai_disclosure": "A short note for readers about any AI used on the book.",
    "dedication": "A short dedication page. You can type it on this step.",
    "epigraph": "A quotation at the start of the book, if you have one.",
    "contents": "A table of contents, which KDP expects inside the book.",
    "foreword": "A foreword, if someone has written one for the book.",
    "preface": "A preface in your own words, if you want one.",
    "maps": "A maps page, if you have map images to include.",
    "afterword": "A short afterword at the end of the book.",
    "authors_note": "An author's note, if you want to add one.",
    "acknowledgments": "A page thanking people who helped.",
    "dramatis_personae": "A list of characters, if you keep one.",
    "glossary": "A glossary of terms, if the story needs one.",
    "about_author": "Your bio. This uses the About page from your master folder.",
    "also_by": "A list of your other books, from the master Also By list.",
    "sneak_peek": "A peek at the next book, if you have one ready.",
    "author_links": "Links to your site and socials, from your master folder.",
}

# Included when they have content (On = auto). The rest start Off.
DEFAULT_ON = {
    "title_page", "copyright", "contents", "about_author", "also_by", "author_links",
}

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".tif", ".tiff"}


def defaults() -> dict:
    """Starting values for the wizard: toolkit home, author from the master, matter blurbs."""
    from . import master as mst, profile as pr
    dest, _made = mst.ensure_default_master()
    author = {}
    try:
        author = mst._read_mapping(dest / "author.yaml") if (dest / "author.yaml").is_file() else {}
    except Exception:
        author = {}
    name = (author.get("pen_name") or author.get("legal_name") or "").strip()
    if mst._is_placeholder(name):
        name = ""
        prof = pr.load_profile()
        for key in ("pen_name", "legal_name"):
            val = (prof.get(key) or "").strip()
            if val and not mst._is_placeholder(val):
                name = val
                break
    about = bool(mst.find_page(dest, "about-the-author") or mst.find_page(dest, "about-author") or (author.get("bio") and not mst._is_placeholder(author.get("bio"))))
    also = (dest / "also-by.yaml").is_file()
    links = bool(author.get("website") or author.get("social") or author.get("custom_links"))
    copyright_ok = (dest / "copyright.yaml").is_file() or (dest / "copyright.md").is_file()
    home = toolkit_home()
    return {
        "home": str(home),
        "author": name,
        "master": str(dest),
        "has_copyright": copyright_ok,
        "has_about": about,
        "has_also_by": also,
        "has_links": links,
        "blurbs": dict(SECTION_BLURBS),
        "default_on": sorted(DEFAULT_ON),
        "sections": [k for k in SECTION_BLURBS],
    }


def _chapter_paths(folder: str = "", files: list | None = None) -> list[Path]:
    out: list[Path] = []
    seen: set[Path] = set()
    for raw in files or []:
        p = Path(str(raw)).expanduser()
        if not p.is_file():
            raise ConfigError(f"file not found: {p}")
        if p.suffix.lower() not in EXTS:
            raise ConfigError(f"not a chapter file (.md, .txt or .docx): {p}")
        r = p.resolve()
        if r not in seen:
            seen.add(r)
            out.append(r)
    if folder:
        d = Path(folder).expanduser()
        if not d.is_dir():
            raise ConfigError(f"folder not found: {d}")
        d = d.resolve()
        candidates = []
        here = find_files(d)
        sub = find_files(d / "chapters") if (d / "chapters").is_dir() else []
        candidates = here or sub
        for p in candidates:
            r = p.resolve()
            if r not in seen:
                seen.add(r)
                out.append(r)
    return out


def scan_chapters(folder: str = "", files: list | None = None) -> list[dict]:
    """List chapter files with titles and word counts. Does not modify any file."""
    rows = []
    for p in _chapter_paths(folder, files):
        try:
            ch = load_chapter(p)
            rows.append({"path": str(p), "name": p.name, "title": ch.title or p.stem, "words": chapter_words(ch)})
        except Exception as e:  # noqa: BLE001
            rows.append({"path": str(p), "name": p.name, "title": p.stem, "words": 0, "error": str(e)})
    return rows


def _dest_name(index: int, src: Path, title: str) -> str:
    slug = book_slug(title or src.stem)[:50]
    ext = src.suffix.lower() if src.suffix else ".md"
    if ext == ".markdown":
        ext = ".md"
    return f"{index:02d}-{slug}{ext}"


def _write_config(root: Path, data: dict) -> None:
    text = (
        f"# {data['title']}: book config. See the README for every option.\n"
        + yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
    )
    (root / "book.yaml").write_text(text, encoding="utf-8")


def create_book(
    title: str,
    author: str,
    subtitle: str = "",
    series: str = "",
    number=None,
    chapters: list | None = None,
    sections: dict | None = None,
    dedication: str = "",
    cover: str | None = None,
    dest: str | Path | None = None,
    build: bool = True,
) -> dict:
    """Create ``<home>/<slug>/`` (or ``dest``), copy chapters (leave originals in place), optionally build.

    ``chapters`` is a list of source paths, in the order they should appear. An empty list starts
    with the usual placeholder chapter. ``sections`` maps section id to True (On / auto) or False (Off).
    """
    from .init import CH1, DIRS
    title = (title or "").strip()
    author = (author or "").strip() or "Author Name"
    if not title:
        raise ConfigError("a title is required")
    root = Path(dest).expanduser() if dest else toolkit_home() / book_slug(title)
    if (root / "book.yaml").exists():
        raise FileExistsError(f"{root / 'book.yaml'} already exists; not overwriting")
    root.mkdir(parents=True, exist_ok=True)
    for d in DIRS:
        (root / d).mkdir(parents=True, exist_ok=True)
    (root / ".gitignore").write_text("output/\nbackups/\n.seriousbooks-state.json\n.env\n", encoding="utf-8")

    copied = []
    sources = [Path(str(p)).expanduser().resolve() for p in (chapters or [])]
    for i, src in enumerate(sources, 1):
        if not src.is_file():
            raise ConfigError(f"file not found: {src}")
        # Title from the file itself when possible, for a tidy destination name.
        try:
            label = load_chapter(src).title or src.stem
        except Exception:
            label = src.stem
        name = _dest_name(i, src, label)
        target = root / "chapters" / name
        n = 2
        while target.exists():
            target = root / "chapters" / _dest_name(i, src, f"{label}-{n}")
            n += 1
        shutil.copy2(src, target)  # copy only; never move or delete the original
        if not src.is_file():
            raise ConfigError(f"original chapter is missing after copy (it was not supposed to be moved): {src}")
        copied.append({"source": str(src), "dest": target.relative_to(root).as_posix()})
    if not copied:
        (root / "chapters" / "01-chapter-one.md").write_text(CH1, encoding="utf-8")

    cover_rel = None
    if cover:
        img = Path(cover).expanduser()
        if not img.is_file():
            raise ConfigError(f"cover image not found: {img}")
        if img.suffix.lower() not in IMAGE_EXTS:
            raise ConfigError(f"cover should be an image file (jpg, png, webp, …): {img}")
        ext = ".jpg" if img.suffix.lower() in {".jpg", ".jpeg"} else img.suffix.lower()
        dest_cover = root / "cover" / f"cover{ext}"
        shutil.copy2(img, dest_cover)
        if not img.is_file():
            raise ConfigError(f"original cover is missing after copy (it was not supposed to be moved): {img}")
        cover_rel = dest_cover.relative_to(root).as_posix()

    cfg: dict = {"title": title, "author": author, "language": "en"}
    if (subtitle or "").strip():
        cfg["subtitle"] = subtitle.strip()
    if (series or "").strip():
        cfg["series"] = series.strip()
    if number not in (None, ""):
        try:
            cfg["number"] = int(number)
        except (TypeError, ValueError):
            cfg["number"] = number
    if (dedication or "").strip():
        cfg["dedication"] = dedication.strip()
    if cover_rel:
        cfg["cover"] = cover_rel
    off = {k: False for k, v in (sections or {}).items() if v is False or v in ("off", "false", "0")}
    if (dedication or "").strip():
        off.pop("dedication", None)
    if off:
        cfg["sections"] = off
    _write_config(root, cfg)

    result = {
        "path": str(root.resolve()),
        "title": title,
        "copied": copied,
        "cover": cover_rel,
        "files": [],
        "build": None,
        "check": None,
    }
    if build:
        from .gui import run_cli
        built = run_cli(["build", str(root)])
        checked = run_cli(["check", str(root)])
        result["build"] = built
        result["check"] = checked
        result["files"] = sorted(
            f.relative_to(root).as_posix()
            for d in ("output", "cover")
            if (root / d).is_dir()
            for f in (root / d).rglob("*")
            if f.is_file()
        )[-60:]
        result["epub"] = next((f for f in result["files"] if f.endswith(".epub")), None)
    return result
