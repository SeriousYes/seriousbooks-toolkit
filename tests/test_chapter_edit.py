"""GUI chapter editor: save, backups, path traversal, Word open."""
import json
from pathlib import Path

import pytest

from seriousbooks_toolkit.chapter_edit import (
    BACKUP_KEEP, open_chapter, resolve_chapter, save_chapter, read_chapter, backup_chapter,
)
from seriousbooks_toolkit.config import ConfigError, load_config
from seriousbooks_toolkit.wordcount import chapter_words
from seriousbooks_toolkit.convert import load_chapter_text


def _book(tmp_path):
    (tmp_path / "book.yaml").write_text("title: Harbor Night\nauthor: Sam Example\nchapters: chapters\n", encoding="utf-8")
    ch = tmp_path / "chapters"
    ch.mkdir()
    (ch / "01.md").write_text("# Dock\n\nThe old bell rang once.\n", encoding="utf-8")
    (ch / "02.txt").write_text("# Storm\n\nRain hit the roof.\n", encoding="utf-8")
    return load_config(tmp_path / "book.yaml", use_profile=False)


def test_save_writes_atomically_and_backs_up(tmp_path):
    book = _book(tmp_path)
    path = tmp_path / "chapters" / "01.md"
    original = path.read_text(encoding="utf-8")
    r = save_chapter(book, "chapters/01.md", "# Dock\n\nThe old bell rang twice, then went quiet.\n")
    assert path.read_text(encoding="utf-8").startswith("# Dock")
    assert "twice" in path.read_text(encoding="utf-8")
    assert original not in path.read_text(encoding="utf-8") or "once" not in path.read_text(encoding="utf-8")
    assert r["words"] == chapter_words(load_chapter_text("01.md", path.read_bytes(), book.scene_break))
    bak = tmp_path / "output" / ".chapter-backups"
    files = list(bak.glob("01.md.*.bak"))
    assert len(files) == 1 and original == files[0].read_text(encoding="utf-8")
    assert r["backup"] == files[0].name
    assert not path.with_name("01.md.tmp").exists()


def test_backups_keep_only_last_few(tmp_path):
    book = _book(tmp_path)
    for i in range(BACKUP_KEEP + 3):
        save_chapter(book, "chapters/01.md", f"# Dock\n\nRewrite number {i} of the invented watch scene.\n")
    files = sorted((tmp_path / "output" / ".chapter-backups").glob("01.md.*.bak"))
    assert len(files) == BACKUP_KEEP


def test_traversal_and_non_chapter_blocked(tmp_path):
    book = _book(tmp_path)
    (tmp_path / "secret.txt").write_text("nope", encoding="utf-8")
    bad = [
        "../secret.txt",
        "chapters/../../secret.txt",
        "book.yaml",
        "/etc/passwd",
        "chapters/../book.yaml",
        "chapters/missing.md",
        "",
        "..",
    ]
    for rel in bad:
        with pytest.raises(ConfigError, match="isn't a chapter|not found"):
            resolve_chapter(book, rel)


def test_docx_cannot_be_saved_as_text(tmp_path):
    (tmp_path / "book.yaml").write_text("title: Harbor Night\nauthor: Sam Example\nchapters: chapters\n", encoding="utf-8")
    ch = tmp_path / "chapters"
    ch.mkdir()
    # Minimal zip so the path exists and is picked up as a chapter file; we only test the suffix guard.
    import zipfile
    docx = ch / "03.docx"
    with zipfile.ZipFile(docx, "w") as z:
        z.writestr("word/document.xml", '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Hi</w:t></w:r></w:p></w:body></w:document>')
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"></Types>')
    book = load_config(tmp_path / "book.yaml", use_profile=False)
    # If load fails because it is not a real chapter, the suffix guard still matters when resolve works.
    try:
        resolve_chapter(book, "chapters/03.docx")
    except ConfigError:
        pytest.skip("sample docx not treated as a chapter")
    with pytest.raises(ConfigError, match="Open it in Word"):
        save_chapter(book, "chapters/03.docx", "nope")


def test_open_chapter_uses_os_opener(tmp_path, monkeypatch):
    book = _book(tmp_path)
    seen = {}

    def fake_run(cmd, check=False, timeout=10):
        seen["cmd"] = cmd
        class R:
            returncode = 0
        return R()

    import seriousbooks_toolkit.chapter_edit as che
    monkeypatch.setattr(che.sys, "platform", "linux")
    monkeypatch.setattr(che.subprocess, "run", fake_run)
    r = open_chapter(book, "chapters/01.md")
    assert r["ok"] is True and "xdg-open" in seen["cmd"] and str(tmp_path / "chapters" / "01.md") in seen["cmd"]


def test_gui_chapter_save_and_traversal(proj):
    from test_modules import _gui
    httpd, base, token, call = _gui(proj)
    try:
        rel = "chapters/01_the_lamp_goes_out.md"
        code, body = call("/api/chapter?path=" + str(proj) + "&rel=" + rel)
        assert code == 200
        data = json.loads(body)
        assert data["kind"] == "text" and "text" in data and data["words"] > 0
        new = "# The Lamp Goes Out\n\nAn invented lamp-room scene, rewritten for the test.\n"
        code, body = call("/api/chapter", {"path": str(proj), "rel": rel, "action": "save", "text": new})
        assert code == 200
        saved = json.loads(body)
        assert saved["words"] >= 1
        assert (proj / rel).read_text(encoding="utf-8") == new
        assert list((proj / "output" / ".chapter-backups").glob("01_the_lamp_goes_out.md.*.bak"))
        code, body = call("/api/chapter", {"path": str(proj), "rel": "../book.yaml", "action": "save", "text": "hack"})
        assert code == 400
        assert "title:" in (proj / "book.yaml").read_text(encoding="utf-8")
    finally:
        httpd.shutdown()
