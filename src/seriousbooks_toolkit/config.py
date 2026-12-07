"""Load and normalise the book config (YAML or TOML)."""
from __future__ import annotations

import re
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import yaml

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib


class ConfigError(Exception):
    pass


@dataclass
class Book:
    data: dict
    base: Path
    title: str
    author: str
    subtitle: str = ""
    language: str = "en"
    identifier: str = ""
    publisher: str = ""
    description: str = ""
    subjects: list = None  # type: ignore[assignment]
    cover: Path | None = None
    chapters_dir: Path = Path("chapters")
    reference_dir: Path = Path("reference")
    scene_break: str = "* * *"
    output: Path | None = None
    grok_model: str = ""
    grok_continuity_model: str = ""
    box_style: str = "box"             # default look of LitRPG boxes: box, double, console, plain (litrpg.box_style)
    rr_box_width: int = 80             # Royal Road box width in percent (litrpg.royalroad_width)
    box_styles: dict = field(default_factory=dict)   # saved looks: litrpg.styles (name -> frame/bg/bar/fg)
    store: str = "kdp"                 # store preset: kdp, apple, kobo, google, d2d, generic (see stores.py)
    master_dir: Path | None = None     # the shared master folder this book inherits from, if any
    master_source: str = ""            # 'book.yaml' | 'SERIOUSBOOKS_MASTER' | 'setup profile' | 'parent folder'
    raw: dict = None                   # type: ignore[assignment]  # what the book's own config file says
    master_data: dict = None           # type: ignore[assignment]  # defaults contributed by the master folder
    master_keys: set = None            # type: ignore[assignment]  # dotted keys the master's author.yaml filled in

    @property
    def matter_dirs(self) -> list[Path]:
        """Where loose front/back matter files (foreword.md, acknowledgments.docx...) are looked up."""
        return [self.base / d for d in ("front", "back", "matter")]

    def interludes_enabled(self) -> bool:
        inter = (self.data.get("sections") or {}).get("interludes", True)
        return bool(inter.get("enabled", True) if isinstance(inter, dict) else inter)

    def spec(self, sid: str) -> dict:
        """Merged settings for one section: top-level key (text / list / mapping) plus sections.<id>."""
        top = self.data.get(sid)
        s = (self.data.get("sections") or {}).get(sid)
        d: dict = {}
        if isinstance(top, str):
            d["text"] = top
        elif isinstance(top, list):
            d["items"] = top
        elif isinstance(top, dict):
            if sid == "author_links" and not set(top) & {"items", "enabled", "title"}:
                d["items"] = [{"label": k, "url": v} for k, v in top.items()]
            else:
                d.update(top)
        if isinstance(s, bool):
            d["enabled"] = s
        elif isinstance(s, dict):
            d.update(s)
        return d


def _as_list(v, name):
    if v in (None, ""):
        return []
    if not isinstance(v, list):
        raise ConfigError(f"'{name}' must be a list")
    return v


CONFIG_NAMES = ("book.yaml", "book.yml", "book.toml", "seriousbooks.yaml", "seriousbooks.yml", "seriousbooks.toml")


def find_config(folder: str | Path) -> Path | None:
    """The toolkit config file directly inside a folder, or None."""
    d = Path(folder)
    return next((d / n for n in CONFIG_NAMES if (d / n).is_file()), None)


def resolve_config(path: str | Path) -> Path:
    """A config file path, or a project folder (the config inside it is found). Raises ConfigError."""
    p = Path(path)
    if p.is_dir():
        found = find_config(p)
        if not found:
            raise ConfigError(f"no book config in {p} (looked for {', '.join(CONFIG_NAMES)})")
        return found
    return p


def load_config(path: str | Path, use_profile: bool = True) -> Book:
    p = resolve_config(path)
    if not p.is_file():
        raise ConfigError(f"config not found: {p}")
    raw = p.read_bytes()
    try:
        data = tomllib.loads(raw.decode("utf-8")) if p.suffix == ".toml" else yaml.safe_load(raw)
    except Exception as e:  # noqa: BLE001
        raise ConfigError(f"could not parse {p}: {e}") from e
    if not isinstance(data, dict):
        raise ConfigError("config must be a mapping of keys to values")
    base = p.resolve().parent
    raw = data
    master_dir, master_source, master_data, master_author, master_keys = None, "", {}, {}, set()
    if use_profile and data.get("master", True) is not False:
        from . import master as mst
        master_dir, master_source = mst.resolve_master(base, data)
        if master_dir:
            data, master_data, master_author = mst.apply_master(data, master_dir, base)
    prof_on = use_profile and data.get("profile", True) is not False
    user = None
    if prof_on or master_author:
        from .profile import apply_profile, load_profile
        user = load_profile() if prof_on else {}
        if master_author:
            from . import master as mst
            merged = apply_profile(data, mst.merge_profiles(user, master_author))
            user_only = apply_profile(data, user) if user else data
            flat_user = mst._flatten(user_only)
            master_keys = {k for k, v in mst._flatten(merged).items() if flat_user.get(k, object()) != v}
            data = merged
        else:
            data = apply_profile(data, user)
    for key in ("title", "author"):
        if not str(data.get(key, "")).strip():
            raise ConfigError(f"'{key}' is required")
    title, author = str(data["title"]).strip(), str(data["author"]).strip()
    b = Book(data=data, base=base, title=title, author=author, master_dir=master_dir,
             master_source=master_source, raw=raw, master_data=master_data, master_keys=master_keys)
    b.subtitle = str(data.get("subtitle") or "").strip()
    b.language = str(data.get("language") or "en").strip()
    if not re.match(r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$", b.language):
        raise ConfigError(f"'language' must be a language code like en or en-US, got {b.language!r}")
    # Stable id: the same title+author always gives the same urn unless you set one.
    b.identifier = str(data.get("identifier") or "") or "urn:uuid:" + str(
        uuid.uuid5(uuid.NAMESPACE_URL, f"seriousbooks-toolkit:{title}:{author}"))
    b.publisher = str(data.get("publisher") or "")
    b.description = str(data.get("description") or "").strip()
    b.subjects = [str(s) for s in _as_list(data.get("subjects"), "subjects")]
    if data.get("cover"):
        b.cover = base / str(data["cover"])
        if not b.cover.is_file():
            raise ConfigError(f"cover image not found: {b.cover}")
        if b.cover.suffix.lower() not in (".jpg", ".jpeg", ".png"):
            raise ConfigError("cover must be .jpg, .jpeg or .png (JPEG recommended for KDP)")
    b.chapters_dir = base / str(data.get("chapters_dir") or "chapters")
    b.reference_dir = base / str(data.get("reference_dir") or "reference")
    b.scene_break = str(data.get("scene_break") or "* * *")
    if data.get("output"):
        b.output = base / str(data["output"])
    b.grok_model = str((data.get("grok") or {}).get("model") or "")
    b.grok_continuity_model = str((data.get("grok") or {}).get("continuity_model") or "")
    lit = data.get("litrpg") or {}
    if not isinstance(lit, dict):
        raise ConfigError("litrpg: must be a mapping, for example litrpg: {box_style: double}")
    from .statbox import STYLES as _BOX_STYLES
    b.box_style = str(lit.get("box_style") or "box").strip().lower()
    if b.box_style not in _BOX_STYLES:
        raise ConfigError(f"litrpg.box_style must be one of {', '.join(_BOX_STYLES)}, got {b.box_style!r}")
    from .statbox import normalize_styles as _norm_styles
    try:
        b.box_styles = _norm_styles(lit.get("styles"))
    except ValueError as e:
        raise ConfigError(str(e)) from e
    try:
        b.rr_box_width = int(lit.get("royalroad_width") or 80)
    except (TypeError, ValueError) as e:
        raise ConfigError("litrpg.royalroad_width must be a whole number of percent, like 80") from e
    if not 30 <= b.rr_box_width <= 100:
        raise ConfigError("litrpg.royalroad_width must be between 30 and 100 (percent of the page width)")
    from .stores import normalize as _store
    b.store = _store(data.get("store"))
    for k, v in (data.get("sections") or {}).items():
        if not isinstance(v, (bool, dict)):
            raise ConfigError(f"sections.{k} must be true/false or a mapping")
    return b
