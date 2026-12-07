"""Typography themes, font embedding, fences, KDP typography checks, print and GUI preview."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from seriousbooks_toolkit.build import build_epub
from seriousbooks_toolkit.config import ConfigError, load_config
from seriousbooks_toolkit.convert import format_fence, md_block
from seriousbooks_toolkit import kdp, typography as typo
from seriousbooks_toolkit.print import build_print_pdf
from tests.conftest import rewrite


def test_format_chapter_number():
    assert typo.format_chapter_number(1, "none") == ""
    assert typo.format_chapter_number(12, "numeral") == "Chapter 12"
    assert typo.format_chapter_number(12, "word") == "Chapter Twelve"
    assert typo.format_chapter_number(21, "word") == "Chapter Twenty-One"
    assert typo.format_chapter_number(14, "roman") == "Chapter XIV"
    assert typo.format_chapter_number(4, "roman") == "Chapter IV"


def test_resolve_themes_and_unknown():
    classic = typo.resolve(None, {"theme": "classic"})
    assert classic.body.family == "EB Garamond" and classic.respect_reader and classic.align == "justify"
    fantasy = typo.resolve(None, {"theme": "fantasy"})
    assert fantasy.drop_cap and fantasy.first_line_small_caps and fantasy.number_style == "word"
    fantasy.body.paths["regular"].is_file()
    with pytest.raises(ConfigError, match="unknown typography theme"):
        typo.resolve(None, {"theme": "not-a-theme"})
    with pytest.raises(ConfigError, match="relative unit"):
        typo.resolve(None, {"theme": "classic", "size": "16px"})


def test_user_theme_file(book, tmp_path, monkeypatch):
    (book.base / "themes").mkdir()
    (book.base / "themes" / "coastal.yaml").write_text(
        "body_font: merriweather\nalign: left\nchapter: {number: roman, show_title: true}\n", encoding="utf-8")
    t = typo.resolve(book, {"theme": "coastal"})
    assert t.body.family == "Merriweather" and t.align == "left" and t.number_style == "roman"


def test_custom_font_license_warning(book, tmp_path):
    src = typo.bundled_dir("eb-garamond") / "Regular.ttf"
    dest = book.base / "fonts" / "mine.ttf"
    dest.parent.mkdir()
    dest.write_bytes(src.read_bytes())
    t = typo.resolve(book, {"theme": "classic", "body_font": {"name": "Mine", "regular": "fonts/mine.ttf"}})
    assert any("right to embed" in w for w in t.warnings)
    assert t.body.family == "Mine" and not t.body.bundled


def test_fenced_stats_and_letters():
    h = md_block("Intro.\n\n```stats\nName: Wren\nRole: Keeper\n```\n\n```letter\nDear Hobb,\n\nThe lamp is out.\n```\n")
    assert 'class="sbx sbx-stats"' in h and 'class="sbx-k"' in h and "Wren" in h
    assert 'class="letter"' in h and "Dear Hobb" in h
    assert "<pre>" not in h and "<code>" not in h
    box = format_fence("stats", "HP: 12")
    assert "HP" in box and "12" in box



def test_bare_fence_with_no_language_does_not_crash():
    h = md_block("Intro.\n\n```\njust a bare fence\n```\n\nOutro.\n")
    assert "just a bare fence" in h


def test_epub_embeds_fonts_and_relative_css(book, tmp_path):
    book.data["typography"] = {"theme": "fantasy"}
    r = build_epub(book, tmp_path / "typo.epub")
    with zipfile.ZipFile(r.path) as z:
        names = z.namelist()
        fonts = [n for n in names if n.startswith("OEBPS/fonts/")]
        assert fonts and all(n.endswith(".ttf") for n in fonts)
        opf = z.read("OEBPS/content.opf").decode()
        assert 'media-type="font/ttf"' in opf
        css = z.read("OEBPS/style.css").decode()
        assert "@font-face" in css and "EB Garamond" in css and "Crimson Pro" in css
        assert "font-size: 16px" not in css and "font-size: 12pt" not in css
        assert "reader defaults" in css  # respect_reader
        ch = z.read("OEBPS/ch001.xhtml").decode()
        assert 'class="chapter"' in ch and 'class="ch-head"' in ch and "Chapter One" in ch
        assert 'class="first"' in ch and "ornament" in ch
        # no obfuscation encryption.xml
        assert not any(n.endswith("encryption.xml") for n in names)
    findings = kdp.check_epub(str(r.path))
    msgs = [f.msg for f in findings]
    assert not any("fixed unit" in m for m in msgs)
    assert not any("not embedded" in m for m in msgs)
    assert not any("not in the EPUB" in m for m in msgs)


def test_respect_reader_off_sets_relative_body_size(book, tmp_path):
    book.data["typography"] = {"theme": "classic", "respect_reader": False, "size": "1.05em"}
    r = build_epub(book, tmp_path / "rr.epub")
    css = zipfile.ZipFile(r.path).read("OEBPS/style.css").decode()
    assert "font-size: 1.05em" in css
    assert not any("fixed unit" in f.msg for f in kdp.check_epub(str(r.path)))


def test_kdp_flags_fixed_size_and_missing_font(book, tmp_path):
    r = build_epub(book, tmp_path / "b.epub")

    def add_px(s):
        return s + "\nbody { font-size: 16px; color: #123; }\n"

    from tests.test_kdp import _mutate
    bad = _mutate(r.path, tmp_path, add_px, "OEBPS/style.css")
    msgs = [f.msg for f in kdp.check_epub(bad)]
    assert any("fixed unit px" in m or "16px" in m for m in msgs)
    assert any("color" in m for m in msgs)

    def add_missing(s):
        return s + '\n@font-face { font-family: "Ghost"; src: url("fonts/ghost.ttf") format("truetype"); }\n p { font-family: "Ghost", serif; }\n'

    missing = _mutate(r.path, tmp_path, add_missing, "OEBPS/style.css")
    msgs = [f.msg for f in kdp.check_epub(missing)]
    assert any("ghost.ttf" in m and "not in the EPUB" in m for m in msgs)
    assert any("Ghost" in m and "not embedded" in m for m in msgs) or any("ghost" in m.lower() for m in msgs)


def test_print_uses_typography_font(book, tmp_path):
    book.data["typography"] = {"theme": "classic"}
    book.data.setdefault("kdp", {})
    out = tmp_path / "interior.pdf"
    info = build_print_pdf(book, out)
    assert out.is_file() and info["pages"] >= 24
    assert "Garamond" in info["font"] or "EB" in info["font"]
    # typography path should not fall back to Helvetica-only
    assert info["font"] != "Helvetica"


def test_epubcheck_with_typography(book, tmp_path):
    book.data["typography"] = {"theme": "classic"}
    r = build_epub(book, tmp_path / "typo-check.epub")
    findings = kdp.run_epubcheck(str(r.path))
    kinds = {f.level for f in findings}
    assert "error" not in kinds and "fatal" not in kinds, [f.msg for f in findings]


def test_gui_typography_preview(proj):
    from tests.test_modules import _gui
    httpd, base, token, call = _gui(proj)
    try:
        sch = json.loads(call("/api/schema")[1])
        assert "classic" in sch["typography_themes"] and "eb-garamond" in sch["typography_fonts"]
        code, body = call("/api/typography/preview", {"path": str(proj), "typography": {"theme": "fantasy"}})
        assert code == 200
        data = json.loads(body)
        assert "@font-face" in data["html"] and "Chapter" in data["html"] and "data:font" in data["html"]
    finally:
        httpd.shutdown()
