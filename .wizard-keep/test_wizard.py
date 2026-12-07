"""New book wizard: scan, create (never move originals), and GUI endpoints."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
import yaml

from seriousbooks_toolkit.config import ConfigError, load_config
from seriousbooks_toolkit.profile import book_slug, toolkit_home
from seriousbooks_toolkit.wizard import create_book, defaults, scan_chapters
from tests.test_modules import _gui

# Invented sample only — never use unpublished manuscript text.
CH1 = """# The River Clock

Mira wound the brass key and the river clock began to tick, counting
the slow hours of a quiet afternoon in the workshop.
"""
CH2 = """# The Lost Pendulum

Under the floorboards she found the missing pendulum, wrapped in a
strip of faded blue cloth that still smelled of machine oil.
"""
def _cover_png(path: Path) -> Path:
    from PIL import Image
    Image.new("RGB", (1600, 2560), "#165e5a").save(path)
    return path


def _sources(tmp_path: Path) -> tuple[Path, Path]:
    src = tmp_path / "originals"
    src.mkdir()
    a = src / "river-clock.md"
    b = src / "lost-pendulum.md"
    a.write_text(CH1, encoding="utf-8")
    b.write_text(CH2, encoding="utf-8")
    return a, b


def _fingerprint(p: Path) -> tuple[str, int, int]:
    data = p.read_bytes()
    return hashlib.sha256(data).hexdigest(), p.stat().st_mtime_ns, p.stat().st_size


def test_scan_chapters_folder_and_files_does_not_modify(tmp_path):
    a, b = _sources(tmp_path)
    before = {p: _fingerprint(p) for p in (a, b)}
    rows = scan_chapters(str(a.parent))
    assert {r["name"] for r in rows} == {"lost-pendulum.md", "river-clock.md"}
    titles = {r["title"] for r in rows}
    assert "The River Clock" in titles and "The Lost Pendulum" in titles
    assert all(r["words"] > 0 for r in rows)
    # natural order: lost-pendulum before river-clock alphabetically, that's fine
    only = scan_chapters("", [str(a)])
    assert len(only) == 1 and only[0]["title"] == "The River Clock"
    for p, fp in before.items():
        assert p.is_file() and _fingerprint(p) == fp


def test_scan_missing_file_errors(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        scan_chapters("", [str(tmp_path / "nope.md")])
    (tmp_path / "notes.pdf").write_bytes(b"%PDF")
    with pytest.raises(ConfigError, match="not a chapter"):
        scan_chapters("", [str(tmp_path / "notes.pdf")])


def test_create_book_copies_and_leaves_originals(tmp_path):
    a, b = _sources(tmp_path)
    cover = tmp_path / "originals" / "cover-art.png"
    _cover_png(cover)
    before = {p: _fingerprint(p) for p in (a, b, cover)}
    dest = tmp_path / "home" / "the-river-clock"
    result = create_book(
        title="The River Clock",
        author="Mina Wells",
        subtitle="A workshop tale",
        series="Harbor Stories",
        number=1,
        chapters=[str(a), str(b)],  # explicit order, river first
        sections={"acknowledgments": False, "title_page": True, "copyright": True},
        dedication="For the clockmakers.",
        cover=str(cover),
        dest=dest,
        build=True,
    )
    for p, fp in before.items():
        assert p.is_file() and _fingerprint(p) == fp, f"original was changed or moved: {p}"

    assert Path(result["path"]) == dest.resolve()
    book = load_config(dest / "book.yaml")
    assert book.title == "The River Clock"
    assert book.data["author"] == "Mina Wells"
    assert book.data["subtitle"] == "A workshop tale"
    assert book.data["series"] == "Harbor Stories" and book.data["number"] == 1
    assert "For the clockmakers." in book.data["dedication"]
    assert book.data["sections"]["acknowledgments"] is False
    assert "title_page" not in book.data.get("sections", {})  # On / auto is omitted
    # Chapters copied in the given order, original names not required
    ch_dir = dest / "chapters"
    copies = sorted(ch_dir.glob("*.md"))
    assert len(copies) == 2
    assert "The River Clock" in copies[0].read_text(encoding="utf-8")
    assert "The Lost Pendulum" in copies[1].read_text(encoding="utf-8")
    assert (dest / "cover" / "cover.png").is_file()
    assert result["cover"] == "cover/cover.png"
    assert result["build"] and result["build"]["code"] == 0
    assert result["epub"] and (dest / result["epub"]).is_file()
    assert result["files"]

    # Second create into the same folder must refuse
    with pytest.raises(FileExistsError):
        create_book(title="The River Clock", author="Mina Wells", dest=dest, build=False)


def test_create_empty_writes_placeholder_under_home(tmp_path):
    dest_default = toolkit_home() / book_slug("Paper Lanterns")
    result = create_book(title="Paper Lanterns", author="Nia Brooks", chapters=[], dest=None, build=False)
    root = Path(result["path"])
    assert root == dest_default.resolve()
    stub = root / "chapters" / "01-chapter-one.md"
    assert stub.is_file() and "Start writing here" in stub.read_text(encoding="utf-8")
    assert result["copied"] == []


def test_create_requires_title(tmp_path):
    with pytest.raises(ConfigError, match="title"):
        create_book(title="  ", author="X", dest=tmp_path / "x", build=False)


def test_wizard_defaults_and_gui_endpoints(tmp_path, monkeypatch):
    monkeypatch.setenv("SERIOUSBOOKS_NO_NATIVE_PICKER", "1")
    a, b = _sources(tmp_path)
    cover = tmp_path / "originals" / "art.png"
    _cover_png(cover)
    before = {p: _fingerprint(p) for p in (a, b, cover)}

    d = defaults()
    assert "blurbs" in d and "copyright" in d["blurbs"] and "title_page" in d["default_on"]
    assert d["home"]

    httpd, base, token, call = _gui(tmp_path)
    try:
        import urllib.request
        html = urllib.request.urlopen(base + "/").read().decode()
        assert "New book" in html
        assert "startWizard" in html and "Create book" in html
        assert "I'll generate a cover later" in html
        assert "helpMarkup" in html and "help-tip" in html
        assert "FIELD_HELP" in html
        assert "The name on the cover and title page." in html
        assert "wiz-progress" in html
        assert "never moved" in html or "not moved" in html

        defs = json.loads(call("/api/wizard/defaults")[1])
        assert defs["blurbs"]["contents"]
        assert "dedication" in defs["sections"]

        listed = json.loads(call("/api/browse/list?path=" + str(a.parent) + "&kind=files")[1])
        names = [e["name"] for e in listed["entries"] if e["type"] == "file"]
        assert "river-clock.md" in names

        imgs = json.loads(call("/api/browse/list?path=" + str(a.parent) + "&kind=image")[1])
        assert "art.png" in [e["name"] for e in imgs["entries"]]

        scanned = json.loads(call("/api/wizard/chapters", {"folder": str(a.parent)})[1])
        assert len(scanned["chapters"]) == 2

        dest = Path(defs["home"]) / "harbor-lanterns"
        payload = {
            "title": "Harbor Lanterns",
            "author": "Mina Wells",
            "subtitle": "Stories from the quay",
            "chapters": [str(a), str(b)],
            "sections": {"acknowledgments": False, "title_page": True},
            "dedication": "For the harbour keepers.",
            "cover": str(cover),
            "dest": str(dest),
            "build": True,
        }
        code, body = call("/api/wizard/create", payload)
        assert code == 200, body
        r = json.loads(body)
        assert Path(r["path"]) == dest.resolve()
        assert r["epub"] and (dest / r["epub"]).is_file()
        assert "Harbor Lanterns" in (dest / "book.yaml").read_text(encoding="utf-8")
        projects = json.loads(call("/api/projects")[1])
        assert any(p["path"] == str(dest.resolve()) for p in projects)
    finally:
        httpd.shutdown()

    for p, fp in before.items():
        assert p.is_file() and _fingerprint(p) == fp
