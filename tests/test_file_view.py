"""In-toolkit file viewer: read, safe Markdown, save/backup, path traversal."""
from __future__ import annotations

import json

import pytest

from seriousbooks_toolkit.config import ConfigError, load_config
from seriousbooks_toolkit.file_view import read_book_file, render_markdown, sanitize_html, save_book_file


def test_render_markdown_is_safe():
    html = render_markdown("# Hello\n\nA **bold** [link](https://example.com).\n\n<script>alert(1)</script>\n")
    assert "<h1>" in html and "<strong>bold</strong>" in html
    assert "https://example.com" in html
    assert "<script" not in html.lower()
    assert "alert(1)" not in html


def test_sanitize_strips_js_urls_and_handlers():
    dirty = '<p onclick="alert(1)"><a href="javascript:alert(1)">x</a><img src="data:text/html,y" alt="z"></p>'
    html = sanitize_html(dirty)
    assert "javascript:" not in html.lower()
    assert "onclick" not in html.lower()
    assert "data:" not in html.lower()
    assert "<p>" in html and "x" in html


def test_read_and_save_review_report(tmp_path):
    (tmp_path / "book.yaml").write_text("title: Harbor Night\nauthor: Sam Example\nchapters: chapters\n", encoding="utf-8")
    (tmp_path / "chapters").mkdir()
    (tmp_path / "chapters" / "01.md").write_text("# Dock\n\nThe bell rang.\n", encoding="utf-8")
    out = tmp_path / "output"
    out.mkdir()
    (out / "review-report.md").write_text(
        "# Draft review: Harbor Night\n\n## Timeline continuity\n\n- **ch1:** The lamp is said to go out at night.\n",
        encoding="utf-8",
    )
    book = load_config(tmp_path / "book.yaml", use_profile=False)
    data = read_book_file(book, "output/review-report.md")
    assert data["kind"] == "markdown" and data["rel"] == "output/review-report.md"
    assert "<h1>" in (data["html"] or "") and "Harbor Night" in (data["html"] or "")
    assert data["text"].startswith("# Draft review")
    saved = save_book_file(book, "output/review-report.md", "# Draft review: Harbor Night\n\nUpdated invented note.\n")
    assert saved["rel"] == "output/review-report.md" and saved["words"] >= 1
    assert "Updated invented note." in (out / "review-report.md").read_text(encoding="utf-8")
    assert list((out / ".chapter-backups").glob("review-report.md.*.bak"))


def test_traversal_and_dot_folders_blocked(tmp_path):
    (tmp_path / "book.yaml").write_text("title: Harbor Night\nauthor: Sam Example\nchapters: chapters\n", encoding="utf-8")
    (tmp_path / "chapters").mkdir()
    (tmp_path / "chapters" / "01.md").write_text("# Dock\n\nThe bell rang.\n", encoding="utf-8")
    out = tmp_path / "output"
    out.mkdir()
    (out / "review-report.md").write_text("# Review\n", encoding="utf-8")
    (out / ".grok-cache").mkdir()
    (out / ".grok-cache" / "abc.json").write_text("{}", encoding="utf-8")
    book = load_config(tmp_path / "book.yaml", use_profile=False)
    yaml_text = (tmp_path / "book.yaml").read_text(encoding="utf-8")
    for rel in ("../book.yaml", "output/../book.yaml", "output/.grok-cache/abc.json", "/etc/passwd"):
        with pytest.raises(ConfigError, match="isn't in this book"):
            read_book_file(book, rel)
        with pytest.raises(ConfigError, match="isn't in this book"):
            save_book_file(book, rel, "hack")
    assert (tmp_path / "book.yaml").read_text(encoding="utf-8") == yaml_text


def test_gui_view_read_save_and_traversal(proj):
    from test_modules import _gui
    (proj / "output").mkdir(exist_ok=True)
    report = proj / "output" / "review-report.md"
    report.write_text("# Draft review: The Lighthouse at Marrow Bay\n\nAn invented note.\n", encoding="utf-8")
    httpd, base, token, call = _gui(proj)
    try:
        code, body = call("/api/view?path=" + str(proj) + "&rel=output/review-report.md")
        assert code == 200
        data = json.loads(body)
        assert data["kind"] == "markdown" and "<h1>" in (data["html"] or "")
        new = "# Draft review: The Lighthouse at Marrow Bay\n\nA second invented note.\n"
        code, body = call("/api/view", {"path": str(proj), "rel": "output/review-report.md", "action": "save", "text": new})
        assert code == 200
        assert report.read_text(encoding="utf-8") == new
        assert list((proj / "output" / ".chapter-backups").glob("review-report.md.*.bak"))
        code, body = call("/api/view", {"path": str(proj), "rel": "../book.yaml", "action": "save", "text": "hack"})
        assert code == 400
        assert "title:" in (proj / "book.yaml").read_text(encoding="utf-8")
        (proj / "output" / ".grok-cache").mkdir(exist_ok=True)
        (proj / "output" / ".grok-cache" / "x.json").write_text("{}", encoding="utf-8")
        code, body = call("/api/view?path=" + str(proj) + "&rel=output/.grok-cache/x.json")
        assert code == 400
    finally:
        httpd.shutdown()
