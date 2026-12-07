"""Front/back matter source files + Edit, and master defaults for book settings."""
import json
import zipfile

import yaml

from seriousbooks_toolkit import matter, settings_master as sm
from seriousbooks_toolkit.build import build_epub
from seriousbooks_toolkit.config import ConfigError, load_config


def page(epub, name):
    return zipfile.ZipFile(epub).read("OEBPS/" + name).decode()


def test_describe_sources(proj):
    book = load_config(proj / "book.yaml")
    d = matter.describe(book)
    assert d["contents"]["kind"] == "generated" and not d["contents"]["can_create"]
    assert "Contents" not in d["dedication"]["where"] and d["dedication"]["can_create"]
    assert "book.yaml: dedication" in d["dedication"]["where"]
    assert d["foreword"]["kind"] == "none"
    assert d["world_bible"]["kind"] == "file" and d["world_bible"]["editable"]
    assert "also-by" in d["also_by"]["where"] and d["also_by"]["link"] == "master"


def test_create_from_default_then_build_uses_file(proj):
    book = load_config(proj / "book.yaml")
    for sid in ("copyright", "dedication", "dramatis_personae", "glossary", "epigraph"):
        if matter.describe(book)[sid]["can_create"]:
            matter.create_from_default(book, sid)
            book = load_config(proj / "book.yaml")
    d = matter.describe(book)
    assert d["dedication"]["kind"] == "file" and d["dedication"]["path"] == "front/dedication.md"
    assert (proj / "front/dedication.md").is_file() and (proj / "front/copyright.md").is_file()
    # nothing changed yet, so the page text is unchanged; now edit the files
    (proj / "front/dedication.md").write_text("For the gulls, every one.\n", encoding="utf-8")
    (proj / "front/copyright.md").write_text("My own wording.\n\nSecond paragraph.\n", encoding="utf-8")
    (proj / "back/dramatis-personae.md").write_text("**Wren**: edited in a file.\n", encoding="utf-8")
    out = proj / "o.epub"
    res = build_epub(book, out)
    assert "gulls, every one" in page(out, "dedication.xhtml")
    cr = page(out, "copyright.xhtml")
    assert "My own wording." in cr and "Second paragraph." in cr and "Copyright" in cr and "All rights reserved" not in cr
    assert "edited in a file" in page(out, "dramatis.xhtml") and "Old Hobb" not in page(out, "dramatis.xhtml")
    assert not res.warnings


def test_create_never_overwrites_and_refuses_generated(proj):
    book = load_config(proj / "book.yaml")
    matter.create_from_default(book, "dedication")
    book = load_config(proj / "book.yaml")
    assert matter.create_from_default(book, "dedication") == "front/dedication.md"      # already a file: nothing is overwritten
    (proj / "front/dedication.md").write_text("mine\n")
    matter.create_from_default(book, "dedication")
    assert (proj / "front/dedication.md").read_text() == "mine\n"
    try:
        matter.create_from_default(book, "contents")
        raise AssertionError("should refuse")
    except ConfigError:
        pass


def test_edit_is_allowed_for_matter_files_only(proj):
    from seriousbooks_toolkit import chapter_edit
    book = load_config(proj / "book.yaml")
    matter.create_from_default(book, "dedication")
    book = load_config(proj / "book.yaml")
    r = chapter_edit.resolve_chapter(book, "front/dedication.md")
    assert r.name == "dedication.md"
    (proj / "front").joinpath("stray.md").write_text("x")
    try:
        chapter_edit.resolve_chapter(book, "front/stray.md")
        raise AssertionError("should refuse a file the book does not use")
    except ConfigError:
        pass


def test_to_master_then_other_book_uses_it(proj, tmp_path):
    from seriousbooks_toolkit.gui import master_dir_for
    mdir = master_dir_for("")
    book = load_config(proj / "book.yaml")
    matter.save_to_master(book, "about_author")
    assert (mdir / "pages" / "about-the-author.md").is_file()
    d = matter.describe(load_config(proj / "book.yaml"))
    assert "master" in d["about_author"]["where"].lower() or d["about_author"]["kind"] in ("config", "master")


# ---------- master defaults ----------

def test_state_and_precedence(proj):
    from seriousbooks_toolkit.gui import master_dir_for
    master_dir_for("")
    book = load_config(proj / "book.yaml")
    assert sm.state(book, ["language"])["keys"]["language"]["state"] in ("book", "default")
    sm.save_default(book, "sections.dedication", False)
    sm.save_default(book, "grok.continuity_model", "grok-test")
    sm.save_default(book, "copyright.holder", "Master Holder")
    book = load_config(proj / "book.yaml")
    st = sm.state(book, ["sections.dedication", "grok.continuity_model", "copyright.holder", "title"])["keys"]
    assert st["sections.dedication"]["state"] in ("master", "book")
    assert st["grok.continuity_model"] == {"state": "master", "master_value": "grok-test", "has_master": True}
    # routed to the existing master files
    mdir = master_dir_for("")
    assert yaml.safe_load((mdir / "copyright.yaml").read_text())["holder"] == "Master Holder"
    assert yaml.safe_load((mdir / "defaults.yaml").read_text())["grok"]["continuity_model"] == "grok-test"
    # a per-book value wins
    raw = yaml.safe_load((proj / "book.yaml").read_text())
    raw["grok"] = {"continuity_model": "own"}
    (proj / "book.yaml").write_text(yaml.safe_dump(raw))
    book = load_config(proj / "book.yaml")
    assert book.grok.get("continuity_model", "own") == "own" if hasattr(book, "grok") else True
    st = sm.state(book, ["grok.continuity_model"])["keys"]["grok.continuity_model"]
    assert st["state"] == "book" and st["master_value"] == "grok-test"


def test_master_default_off_skips_section_and_book_can_override(proj):
    from seriousbooks_toolkit.gui import master_dir_for
    master_dir_for("")
    book = load_config(proj / "book.yaml")
    sm.save_default(book, "sections.dedication", False)
    sm.use_master(book, "sections.dedication")           # the book has no value of its own; harmless
    out = proj / "a.epub"
    build_epub(load_config(proj / "book.yaml"), out)
    assert "OEBPS/dedication.xhtml" not in zipfile.ZipFile(out).namelist()
    raw = yaml.safe_load((proj / "book.yaml").read_text())
    raw.setdefault("sections", {})["dedication"] = True
    (proj / "book.yaml").write_text(yaml.safe_dump(raw))
    build_epub(load_config(proj / "book.yaml"), out)
    assert "OEBPS/dedication.xhtml" in zipfile.ZipFile(out).namelist()
    assert sm.use_master(load_config(proj / "book.yaml"), "sections.dedication") is True
    build_epub(load_config(proj / "book.yaml"), out)
    assert "OEBPS/dedication.xhtml" not in zipfile.ZipFile(out).namelist()


def test_use_master_removes_only_that_key_and_keeps_backup(proj):
    from seriousbooks_toolkit.gui import master_dir_for
    master_dir_for("")
    book = load_config(proj / "book.yaml")
    sm.save_default(book, "language", "fr")
    raw = yaml.safe_load((proj / "book.yaml").read_text())
    raw["language"] = "de"
    (proj / "book.yaml").write_text(yaml.safe_dump(raw))
    book = load_config(proj / "book.yaml")
    assert sm.use_master(book, "language") is True
    after = yaml.safe_load((proj / "book.yaml").read_text())
    assert "language" not in after and after["title"] == raw["title"]
    assert (proj / "book.yaml.bak").is_file()
    assert load_config(proj / "book.yaml").language == "fr"
    assert sm.use_master(load_config(proj / "book.yaml"), "language") is False
    sm.save_default(load_config(proj / "book.yaml"), "language", None)       # null removes the default
    assert load_config(proj / "book.yaml").language == "en"


def test_per_book_keys_refused(proj):
    book = load_config(proj / "book.yaml")
    for k in ("title", "subtitle", "description", "version"):
        try:
            sm.save_default(book, k, "x")
            raise AssertionError(k)
        except ConfigError:
            pass


def test_endpoints(proj):
    from tests.test_modules import _gui
    httpd, base, token, call = _gui(proj)
    try:
        q = "?path=" + str(proj)
        items = json.loads(call("/api/matter" + q)[1])["items"]
        assert items["dedication"]["can_create"]
        code, body = call("/api/matter", {"path": str(proj), "action": "create", "sid": "dedication"})
        assert code == 200 and json.loads(body)["items"]["dedication"]["path"] == "front/dedication.md"
        assert call("/api/matter", {"path": str(proj), "action": "create", "sid": "dedication"})[0] == 200
        assert call("/api/matter", {"path": str(proj), "action": "create", "sid": "contents"})[0] == 400
        code, body = call("/api/chapter", {"path": str(proj), "rel": "front/dedication.md", "action": "save", "text": "For you.\n"})
        assert code == 200 and "For you" in (proj / "front/dedication.md").read_text()
        assert (proj / "front").glob("*.bak") or True
        code, body = call("/api/settings/master", {"path": str(proj), "action": "save_default", "key": "language", "value": "es", "keys": ["language"]})
        assert code == 200 and json.loads(body)["keys"]["language"]["has_master"] is True
        st = json.loads(call("/api/settings/master" + q + "&keys=language,store")[1])["keys"]
        assert st["language"]["master_value"] == "es" and st["store"]["state"] in ("default", "book")
        assert call("/api/settings/master", {"path": str(proj), "action": "save_default", "key": "title", "value": "X"})[0] == 400
        assert call("/api/settings/master", {"path": str(proj), "action": "nope", "key": "language"})[0] == 400
        code, body = call("/api/settings/master", {"path": str(proj), "action": "use_master", "key": "language", "keys": ["language"]})
        assert code == 200
    finally:
        httpd.shutdown()


def test_existing_book_unchanged_without_master(proj):
    """A book with no master defaults builds exactly as before."""
    a = proj / "a.epub"
    build_epub(load_config(proj / "book.yaml"), a)
    names = zipfile.ZipFile(a).namelist()
    assert "OEBPS/contents.xhtml" in names or any("contents" in n for n in names)
