"""A shared "master" folder of established author material that every book inherits.

Layout (every file is optional)::

    _master/
      author.yaml        legal_name, pen_name, copyright_name, bio, photo, website, newsletter, social, custom_links
      copyright.yaml     license, license_text (exact wording), holder, year, lines     (or copyright.md = the exact wording)
      also-by.yaml       the master list of your books, flat or grouped by series; each book leaves itself out
      ai-usage.yaml      ai_disclosure defaults (level, uses, contributions, tools)
      typography.yaml    typography defaults (theme, fonts, sizes)
      defaults.yaml      any other book.yaml keys (publisher, language, cover_theme, kdp, print, ...)
      pages/*.md         reusable pages (about-the-author.md, newsletter.md, afterword.md), referenced by name

Where the folder is found (first hit wins): ``master:`` in book.yaml (``master: false`` turns it off), the
``SERIOUSBOOKS_MASTER`` environment variable, ``master:`` in the setup profile, then a folder named ``_master``
in the book's folder or any parent folder.

Precedence: book.yaml > master folder > setup profile > built-in defaults. Dicts merge key by key, so a book only
states what differs; lists and scalars in book.yaml replace the master's value.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import yaml

from .config import ConfigError

MASTER_DIRNAME = "_master"
FILES = ("author.yaml", "copyright.yaml", "copyright.md", "also-by.yaml", "ai-usage.yaml", "typography.yaml", "defaults.yaml")
PAGE_EXTS = (".md", ".markdown", ".txt")


def deep_merge(base, over):
    """`over` wins. Dicts merge recursively; anything else in `over` replaces `base`."""
    if isinstance(base, dict) and isinstance(over, dict):
        out = dict(base)
        for k, v in over.items():
            out[k] = deep_merge(base[k], v) if k in base else v
        return out
    return over


def _yaml(p: Path):
    try:
        d = yaml.safe_load(p.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        raise ConfigError(f"could not parse master file {p}: {e}") from e
    return d


def _setup_master() -> str:
    from .profile import load_profile
    return str(load_profile().get("master") or "")


def resolve_master(base: Path, data: dict | None = None) -> tuple[Path | None, str]:
    """(master folder, source) for a book living in `base`. Source is 'book.yaml',
    'SERIOUSBOOKS_MASTER', 'setup profile', 'parent folder', or '' when there is none.
    See the module docstring for the search order.
    """
    base = Path(base).resolve()
    explicit = (data or {}).get("master")
    if explicit is False:
        return None, ""
    for src, val in (("book.yaml", explicit), ("SERIOUSBOOKS_MASTER", os.environ.get("SERIOUSBOOKS_MASTER")),
                     ("setup profile", _setup_master())):
        if val:
            p = Path(str(val)).expanduser()
            p = p if p.is_absolute() else base / p
            if not p.is_dir():
                label = "master: in book.yaml" if src == "book.yaml" else (
                    "master: in the setup profile" if src == "setup profile" else src)
                raise ConfigError(f"master folder not found ({label}): {p}")
            return p.resolve(), src
    for d in (base, *base.parents):
        if (d / MASTER_DIRNAME).is_dir():
            return (d / MASTER_DIRNAME).resolve(), "parent folder"
    return None, ""


def find_master(base: Path, data: dict | None = None) -> Path | None:
    """The master folder for a book living in `base`, or None. See the module docstring for the search order."""
    path, _src = resolve_master(base, data)
    return path


def inherited_notice(book) -> str | None:
    """A non-fatal notice when a master folder is applied without an explicit `master:` key in book.yaml."""
    path = getattr(book, "master_dir", None)
    if not path:
        return None
    raw = getattr(book, "raw", None) or {}
    if "master" in raw:
        return None
    source = getattr(book, "master_source", "") or "parent folder"
    if source == "parent folder":
        why = "inherited from a parent folder"
    elif source == "SERIOUSBOOKS_MASTER":
        why = "from SERIOUSBOOKS_MASTER"
    elif source == "setup profile":
        why = "from the setup profile"
    else:
        why = f"from {source}"
    return f"using master folder {path} ({why}). Set master: false in book.yaml to opt out."


def pages_dir(master: Path) -> Path:
    return master / "pages"


def list_pages(master: Path) -> list[str]:
    d = pages_dir(master)
    return sorted(f.stem for f in d.iterdir() if f.is_file() and f.suffix.lower() in PAGE_EXTS) if d.is_dir() else []


def find_page(master: Path | None, name: str) -> Path | None:
    """pages/<name>.md (also with underscores or dashes swapped)."""
    if not master or not name:
        return None
    d = pages_dir(master)
    for n in dict.fromkeys((name, name.replace("_", "-"), name.replace("-", "_"))):
        for ext in PAGE_EXTS:
            if (d / f"{n}{ext}").is_file():
                return d / f"{n}{ext}"
    return None


def load_author(master: Path) -> dict:
    p = master / "author.yaml"
    d = _yaml(p) if p.is_file() else None
    return d if isinstance(d, dict) else {}


def load_also_by(master: Path | None) -> list[dict]:
    """The master Also By list, flattened (title, series, number, ...). Empty when there is none."""
    if not master or not (master / "also-by.yaml").is_file():
        return []
    from .build import normalize_also_by
    return normalize_also_by(_yaml(master / "also-by.yaml"))


def book_defaults(master: Path, base: Path) -> tuple[dict, dict]:
    """(defaults in book.yaml shape, author profile layer) read from the master folder."""
    d: dict = {}
    d = deep_merge(d, _read_mapping(master / "defaults.yaml"))
    cr: dict = {}
    if (master / "copyright.yaml").is_file():
        cr = dict(_read_mapping(master / "copyright.yaml"))
    if (master / "copyright.md").is_file():
        txt = (master / "copyright.md").read_text(encoding="utf-8").strip()
        if txt:
            cr.setdefault("license", "custom")
            cr.setdefault("license_text", txt)
    if cr:
        d["copyright"] = deep_merge(d.get("copyright") or {}, cr)
    if (master / "also-by.yaml").is_file():
        items = load_also_by(master)
        if items:
            d["also_by"] = {"items": items}
    for fn, key in (("ai-usage.yaml", "ai_disclosure"), ("typography.yaml", "typography")):
        if (master / fn).is_file():
            d[key] = deep_merge(d.get(key) or {}, _read_mapping(master / fn))
    author = load_author(master)
    return d, author


def _read_mapping(p: Path) -> dict:
    if not p.is_file():
        return {}
    d = _yaml(p)
    if d is None:
        return {}
    if not isinstance(d, dict):
        raise ConfigError(f"{p} must be a mapping of keys to values")
    return d


def merge_profiles(user: dict, master_author: dict) -> dict:
    """Setup profile underneath, the master's author.yaml on top."""
    return deep_merge(user or {}, {k: v for k, v in master_author.items() if k not in ("bio", "photo")})


def apply_master(data: dict, master: Path, base: Path, use_profile: bool = True) -> tuple[dict, dict, dict]:
    """(effective data, master defaults used, profile layer). Book values in `data` win over the master's."""
    defaults, author = book_defaults(master, base)
    if author.get("publisher") and "publisher" not in defaults:
        defaults["publisher"] = author["publisher"]
    if author.get("language") and "language" not in defaults:
        defaults["language"] = author["language"]
    out = deep_merge(defaults, data)
    out["master"] = str(master)
    bio = str(author.get("bio") or "").strip()
    if bio and not out.get("about_author") and not _has_matter_file(base, ("about-author", "about_author", "about-the-author")) \
            and not any(find_page(master, n) for n in ("about-the-author", "about-author")):
        out["about_author"] = bio
        defaults["about_author"] = bio
    return out, defaults, author


def _has_matter_file(base: Path, stems) -> bool:
    from .convert import find_one
    return any((base / d).is_dir() and any(find_one(base / d, s) for s in stems) for d in ("front", "back", "matter"))


# ---- scaffolding -----------------------------------------------------------------------------------
AUTHOR_TEMPLATE = """# Who you are. Every book inherits this; a book's own book.yaml overrides any key.
legal_name: Jordan Example          # used for the copyright holder unless copyright_name: pen
pen_name: J. Example                # shown as the author on the cover and title page
# copyright_name: legal             # legal | pen
bio: |
  Jordan Example writes cozy mysteries from a very small desk. (Replace with your real bio.)
# photo: photo.jpg                  # path inside this folder
website: https://example.com
newsletter: https://example.com/news
social:                             # handle or full URL
  # x: "@handle"
  # instagram: "@handle"
custom_links: []
"""
COPYRIGHT_TEMPLATE = """# Copyright page defaults. license: all-rights-reserved | cc-by | cc-by-sa | cc-by-nc | cc-by-nc-nd | cc0 | custom
license: all-rights-reserved
# license_text: |                    # your exact wording; overrides the standard text for ANY license type.
#   Copyright (c) 2026 Jordan Example. All rights reserved.   (starting with Copyright (c) YEAR is fine: it is not printed twice)
# lines:
#   - "This is a work of fiction."
"""
ALSOBY_TEMPLATE = """# Your master list of books. Each book leaves itself out of its own Also By page automatically
# (matches the title, or the part after "Series:", ignoring case and punctuation).
- series: The Example Series
  books:
    - title: First Example Book
      number: 1
      # url: https://example.com/book-1
    - title: Second Example Book
      number: 2
- title: A Standalone Example
"""
AIUSAGE_TEMPLATE = """# AI usage defaults (only printed in a book that turns the AI Usage page on: sections: {ai_disclosure: true}).
level: human                        # human | assisted | cowritten | mostly_ai | fully_ai
uses: []
contributions: [concept, plot, characters, drafting, revision, approval]
"""
TYPOGRAPHY_TEMPLATE = """# Typography defaults for every book (omit the file to keep the plain default stylesheet).
theme: classic                      # classic | modern | fantasy | thriller | minimal
"""
DEFAULTS_TEMPLATE = """# Any other book.yaml key every book should share.
language: en
# publisher: Example Press
# cover_theme: midnight
"""
PAGE_TEMPLATE = """# About the Author

{bio}
"""
README = """This folder is your SeriousBooks Toolkit master folder: established author material that every book inherits.
Point a book at it with `master: ../_master` in its book.yaml, set SERIOUSBOOKS_MASTER, or keep the folder named
_master next to your books. `seriousbooks master show <book>` prints what a book actually gets. Docs: README.md of the toolkit.
Reference a page from a book with, e.g.:  about_author: {page: about-the-author}
"""




PROFILE_AUTHOR_KEYS = ("legal_name", "pen_name", "copyright_name", "bio", "photo", "website", "newsletter", "social", "custom_links")
_TEMPLATE_NAMES = {"jordan example", "j. example"}


def _is_placeholder(val) -> bool:
    if val in (None, "", [], {}):
        return True
    if isinstance(val, str):
        s = val.strip().lower()
        if s in _TEMPLATE_NAMES or "example.com" in s or "replace with your real bio" in s:
            return True
    return False


def author_data_empty(data: dict | None) -> bool:
    if not data:
        return True
    return all(_is_placeholder(data.get(k)) for k in PROFILE_AUTHOR_KEYS)


def profile_has_author(profile: dict | None) -> bool:
    if not profile:
        return False
    return any(not _is_placeholder(profile.get(k)) for k in PROFILE_AUTHOR_KEYS)


def fill_author_from_profile(master: Path, profile: dict | None = None) -> bool:
    """Copy missing or placeholder keys in author.yaml from the setup profile. Never overwrites real values."""
    from .profile import load_profile
    prof = profile if profile is not None else load_profile()
    path = Path(master) / "author.yaml"
    current = _read_mapping(path) if path.is_file() else {}
    changed = False
    out = dict(current)
    for k in PROFILE_AUTHOR_KEYS:
        incoming = prof.get(k) if prof else None
        if _is_placeholder(incoming):
            continue
        if _is_placeholder(out.get(k)):
            out[k] = incoming
            changed = True
        elif k == "social" and isinstance(incoming, dict):
            soc = dict(out.get("social") or {})
            for sk, sv in incoming.items():
                if sv and _is_placeholder(soc.get(sk)):
                    soc[sk] = sv
                    changed = True
            out["social"] = soc
    if changed:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# Seeded from your setup profile. Edit freely; a book's book.yaml still wins.\n"
                        + yaml.safe_dump(out, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return changed


def default_master_dir() -> Path:
    from .profile import toolkit_home
    return toolkit_home() / MASTER_DIRNAME


def ensure_default_master(register: bool = True) -> tuple[Path, list[Path]]:
    """Create ``<home>/_master`` with starter files (never overwrites existing ones).

    If the setup profile has no ``master:`` (or it points at a missing folder), register this
    path so every book inherits it unless the book sets ``master:`` or ``master: false``.
    """
    from . import profile as pr
    dest = default_master_dir()
    dest.parent.mkdir(parents=True, exist_ok=True)
    made = init_master(dest, pr.load_profile())
    if fill_author_from_profile(dest, pr.load_profile()):
        pass
    if register:
        prof = pr.load_profile()
        existing = prof.get("master")
        if not existing or not Path(str(existing)).expanduser().is_dir():
            prof["master"] = str(dest.resolve())
            pr.save_profile(prof)
    return dest.resolve(), made


def init_master(path: str | Path, seed_profile: dict | None = None) -> list[Path]:
    """Create a master folder with starter files (never overwrites). Seeds from the setup profile when it has data."""
    root = Path(path).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    (root / "pages").mkdir(exist_ok=True)
    made: list[Path] = []

    def write(name: str, text: str):
        p = root / name
        if not p.exists():
            p.write_text(text, encoding="utf-8")
            made.append(p)
    prof = {k: v for k, v in (seed_profile or {}).items() if v not in (None, "", [], {})}
    seeded = bool(prof)
    if seeded:
        auth = {k: prof[k] for k in ("legal_name", "pen_name", "copyright_name", "website", "newsletter", "social", "custom_links") if k in prof}
        write("author.yaml", "# Seeded from your setup profile. Add bio: and photo: here.\n" + yaml.safe_dump(auth, sort_keys=False, allow_unicode=True))
        cr = {k: prof[k] for k in ("license", "license_text") if k in prof}
        write("copyright.yaml", "# Seeded from your setup profile.\n" + yaml.safe_dump(cr or {"license": "all-rights-reserved"}, sort_keys=False, allow_unicode=True))
        if prof.get("ai_disclosure"):
            write("ai-usage.yaml", "# Seeded from your setup profile.\n" + yaml.safe_dump(prof["ai_disclosure"], sort_keys=False, allow_unicode=True))
    else:
        write("author.yaml", AUTHOR_TEMPLATE)
        write("copyright.yaml", COPYRIGHT_TEMPLATE)
    write("also-by.yaml", ALSOBY_TEMPLATE)
    write("ai-usage.yaml", AIUSAGE_TEMPLATE)
    write("typography.yaml", TYPOGRAPHY_TEMPLATE)
    write("defaults.yaml", DEFAULTS_TEMPLATE)
    write("pages/about-the-author.md", PAGE_TEMPLATE.format(bio="Write a short bio here. Every book can reuse this page."))
    write("README.txt", README)
    return made


def link_book(config_path: str | Path, master: str | Path) -> Path:
    """Add or replace `master: <path>` in a YAML book config, keeping comments. Returns the config file."""
    from .config import resolve_config
    p = resolve_config(config_path)
    if p.suffix == ".toml":
        raise ConfigError("master link supports YAML configs only; add master = \"...\" to your TOML by hand")
    m = Path(master).expanduser()
    if not m.is_dir():
        raise ConfigError(f"master folder not found: {m}")
    try:
        shown = os.path.relpath(m.resolve(), p.resolve().parent)
    except ValueError:
        shown = str(m.resolve())
    text = p.read_text(encoding="utf-8")
    line = f"master: {yaml.safe_dump(shown).strip().removesuffix('...').strip()}"
    if re.search(r"(?m)^master:.*$", text):
        # A function replacement so Windows paths like ..\shared are not
        # treated as regex backslash escapes (\s, \b, ...).
        text = re.sub(r"(?m)^master:.*$", lambda _m: line, text, count=1)
    else:
        text = line + "\n" + text
    p.write_text(text, encoding="utf-8")
    return p


def _flatten(d, prefix="") -> dict:
    out = {}
    if isinstance(d, dict) and d:
        for k, v in d.items():
            out.update(_flatten(v, f"{prefix}{k}."))
    else:
        out[prefix.rstrip(".")] = d
    return out


def effective_report(book) -> dict:
    """{'master': path|None, 'values': {dotted.key: {'value':..., 'from': 'book'|'master'|'setup profile'|'default'}}}"""
    own, mdef = _flatten(getattr(book, "raw", {}) or {}), _flatten(getattr(book, "master_data", {}) or {})
    vals = {}
    for k, v in _flatten({kk: vv for kk, vv in book.data.items() if kk != "master"}).items():
        src = ("book" if k in own else "master" if k in mdef or k in (getattr(book, "master_keys", None) or ())
               else "setup profile")
        vals[k] = {"value": v, "from": src}
    return {"master": str(book.master_dir) if getattr(book, "master_dir", None) else None, "values": vals}


def show_text(book) -> str:
    rep = effective_report(book)
    lines = [f"Book: {book.title} by {book.author}", f"Master folder: {rep['master'] or 'none (no master found)'}",
             "Precedence: book.yaml > master folder > setup profile > built-in defaults", ""]
    for k, e in rep["values"].items():
        v = e["value"]
        s = re.sub(r"\s+", " ", str(v)).strip()
        lines.append(f"{k}: {s[:100] + '...' if len(s) > 100 else s}   [{e['from']}]")
    return "\n".join(lines)
