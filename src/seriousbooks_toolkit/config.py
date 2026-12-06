"""Load and normalise the book config (YAML or TOML)."""
from __future__ import annotations

import re
import sys
import uuid
from dataclasses import dataclass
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

    @property
    def matter_dirs(self) -> list[Path]:
        """Where loose front/back matter files (foreword.md, acknowledgments.docx...) are looked up."""
        return [self.base / d for d in ("front", "back", "matter")]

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


def load_config(path: str | Path, use_profile: bool = True) -> Book:
    p = Path(path)
    if not p.is_file():
        raise ConfigError(f"config not found: {p}")
    raw = p.read_bytes()
    try:
        data = tomllib.loads(raw.decode("utf-8")) if p.suffix == ".toml" else yaml.safe_load(raw)
    except Exception as e:  # noqa: BLE001
        raise ConfigError(f"could not parse {p}: {e}") from e
    if not isinstance(data, dict):
        raise ConfigError("config must be a mapping of keys to values")
    if use_profile and data.get("profile", True) is not False:
        from .profile import apply_profile, load_profile
        data = apply_profile(data, load_profile())
    for key in ("title", "author"):
        if not str(data.get(key, "")).strip():
            raise ConfigError(f"'{key}' is required")
    base = p.resolve().parent
    title, author = str(data["title"]).strip(), str(data["author"]).strip()
    b = Book(data=data, base=base, title=title, author=author)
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
    for k, v in (data.get("sections") or {}).items():
        if not isinstance(v, (bool, dict)):
            raise ConfigError(f"sections.{k} must be true/false or a mapping")
    return b
