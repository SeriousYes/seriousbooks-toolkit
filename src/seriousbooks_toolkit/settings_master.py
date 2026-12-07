"""Master defaults for book settings: where each value comes from, and moving it between a book and the master.

Precedence is the one the toolkit already uses: book.yaml > master folder > built-in default. Any book.yaml setting
can be given a master default (title, subtitle, description and version are different for every book, so the
Book settings page leaves those out). A default is stored in the master folder in the file that already holds
that kind of setting: copyright.* in copyright.yaml, ai_disclosure.* in ai-usage.yaml, typography.* in
typography.yaml, everything else in defaults.yaml. Books that do not mention a setting use the master's value.
"""
from __future__ import annotations

from pathlib import Path

import yaml

from .config import Book, ConfigError

PER_BOOK = {"title", "subtitle", "description", "version", "series", "series_number", "master"}
ROUTES = {"copyright": "copyright.yaml", "ai_disclosure": "ai-usage.yaml", "typography": "typography.yaml"}
_MISSING = object()


def _get(d, dotted: str):
    cur = d
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return _MISSING
        cur = cur[part]
    return cur


def _set(d: dict, dotted: str, value) -> None:
    parts = dotted.split(".")
    for p in parts[:-1]:
        nxt = d.get(p)
        if not isinstance(nxt, dict):
            nxt = d[p] = {}
        d = nxt
    d[parts[-1]] = value


def _del(d: dict, dotted: str) -> bool:
    parts = dotted.split(".")
    chain = [d]
    for p in parts[:-1]:
        if not isinstance(chain[-1].get(p), dict):
            return False
        chain.append(chain[-1][p])
    if parts[-1] not in chain[-1]:
        return False
    del chain[-1][parts[-1]]
    for i in range(len(parts) - 2, -1, -1):          # drop mappings the removal left empty
        if not chain[i + 1]:
            del chain[i][parts[i]]
    return True


def _check_key(key: str) -> None:
    if not key or key.split(".")[0] in PER_BOOK:
        raise ConfigError("Title, subtitle, description and version are different for every book, so they have no master default.")


def _master_values(book: Book) -> dict:
    if not book.master_dir:
        return {}
    from . import master as mst
    return mst.book_defaults(book.master_dir, book.base)[0]


def _section_value(d: dict, sid: str):
    v = (d.get("sections") or {}).get(sid, _MISSING) if isinstance(d.get("sections"), dict) else _MISSING
    if isinstance(v, dict):
        return v.get("enabled", _MISSING)
    return v


def state(book: Book, keys: list[str]) -> dict:
    """{key: {state: 'book'|'master'|'default', master_value, has_master}}. 'book' = set in this book's book.yaml."""
    raw = book.raw or {}
    mvals = _master_values(book)
    out = {}
    for key in keys:
        if key.startswith("sections."):
            b, m = _section_value(raw, key.split(".", 1)[1]), _section_value(mvals, key.split(".", 1)[1])
        else:
            b, m = _get(raw, key), _get(mvals, key)
        out[key] = {"state": "book" if b is not _MISSING else ("master" if m is not _MISSING else "default"),
                    "master_value": None if m is _MISSING else m, "has_master": m is not _MISSING}
    return {"master": str(book.master_dir) if book.master_dir else "", "keys": out}


def _master_folder(book: Book) -> Path:
    if book.master_dir:
        return Path(book.master_dir)
    if "master" in (book.raw or {}) and (book.raw or {}).get("master") is False:
        raise ConfigError("This book has master: false in book.yaml, so it does not use a master folder.")
    from .gui import master_dir_for
    d = master_dir_for("")
    if not d:
        raise ConfigError("Could not create a master folder.")
    return d


def save_default(book: Book, key: str, value) -> str:
    """Write `value` as the master default for `key` (None removes the master default). Returns the file written."""
    _check_key(key)
    d = _master_folder(book)
    top, _, rest = key.partition(".")
    fname = ROUTES.get(top) if rest else None
    fname = fname or "defaults.yaml"
    sub = rest if fname != "defaults.yaml" else key
    p = d / fname
    cur = yaml.safe_load(p.read_text(encoding="utf-8")) if p.is_file() else {}
    cur = cur if isinstance(cur, dict) else {}
    if p.is_file():
        p.with_name(p.name + ".bak").write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
    if value is None:
        _del(cur, sub)
    else:
        _set(cur, sub, value)
    d.mkdir(parents=True, exist_ok=True)
    p.write_text(yaml.safe_dump(cur, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return str(p)


def use_master(book: Book, key: str) -> bool:
    """Remove this book's own value so the master default applies. Returns False if the book had none."""
    _check_key(key)
    from .gui import read_settings, write_settings
    data = read_settings(book.base)
    if key.startswith("sections."):
        sid = key.split(".", 1)[1]
        secs = data.get("sections")
        if not isinstance(secs, dict) or sid not in secs:
            return False
        cur = secs[sid]
        if isinstance(cur, dict):
            if "enabled" not in cur:
                return False
            cur = dict(cur)
            del cur["enabled"]
            if cur:
                secs[sid] = cur
            else:
                del secs[sid]
        else:
            del secs[sid]
        if not secs:
            del data["sections"]
    elif not _del(data, key):
        return False
    write_settings(book.base, data)
    return True
