import zipfile

import pytest

from conftest import rewrite
from seriousbooks_toolkit import kdp
from seriousbooks_toolkit.build import build_epub
from seriousbooks_toolkit.config import ConfigError, load_config


def names(path):
    return zipfile.ZipFile(path).namelist()


def spine_files(path):
    z = zipfile.ZipFile(path)
    opf = z.read("OEBPS/content.opf").decode()
    import re
    ids = re.findall(r'<itemref idref="([^"]+)"', opf)
    hrefs = dict(re.findall(r'<item id="([^"]+)" href="([^"]+)"', opf))
    return [hrefs[i] for i in ids]


def test_build_structure(book, tmp_path):
    r = build_epub(book, tmp_path / "b.epub")
    n = names(r.path)
    assert n[0] == "mimetype"
    for need in ("OEBPS/nav.xhtml", "OEBPS/toc.ncx", "OEBPS/contents.xhtml", "OEBPS/copyright.xhtml", "OEBPS/dedication.xhtml"):
        assert need in n
    sp = spine_files(r.path)
    assert "contents.xhtml" in sp and "nav.xhtml" not in sp          # visible TOC is in the reading order
    assert sp.index("copyright.xhtml") < sp.index("contents.xhtml") < sp.index("ch001.xhtml")
    assert sp.index("about_author.xhtml") > sp.index("ch003.xhtml")
    toc = zipfile.ZipFile(r.path).read("OEBPS/contents.xhtml").decode()
    assert "The Keeper's Log" in toc and "ch003.xhtml" in toc
    assert "Dramatis Personae" in toc


def test_also_by_omits_current_book(book, tmp_path):
    r = build_epub(book, tmp_path / "b.epub")
    ab = zipfile.ZipFile(r.path).read("OEBPS/alsoby.xhtml").decode()
    assert "Clockmaker" in ab and "Salt and Ledger" in ab
    assert "Lighthouse at Marrow Bay" not in ab.split("<h1>")[1]


def test_mixed_formats_all_converted(book, tmp_path):
    r = build_epub(book, tmp_path / "b.epub")
    z = zipfile.ZipFile(r.path)
    assert "The Lamp Goes Out" in z.read("OEBPS/ch001.xhtml").decode()      # .md
    assert "Do not relight" in z.read("OEBPS/ch002.xhtml").decode()         # .txt
    c3 = z.read("OEBPS/ch003.xhtml").decode()                              # .docx
    assert "Gull-Queen" in c3 and "<em>the first sensible thing" in c3


def test_section_toggles(proj, tmp_path):
    b = rewrite(proj, lambda t: t.replace("  glossary: true", "  glossary: false\n  dedication: false\n  about_author: false"))
    n = names(build_epub(b, tmp_path / "b.epub").path)
    assert "OEBPS/dedication.xhtml" not in n and "OEBPS/about_author.xhtml" not in n and "OEBPS/glossary.xhtml" not in n
    assert "OEBPS/contents.xhtml" in n and "OEBPS/copyright.xhtml" in n


def test_custom_order(proj, tmp_path):
    b = rewrite(proj, lambda t: t + "\norder: [cover, title_page, copyright, contents, chapters, about_author, dramatis_personae]\n")
    sp = spine_files(build_epub(b, tmp_path / "b.epub").path)
    assert sp.index("about_author.xhtml") < sp.index("dramatis.xhtml")
    assert "dedication.xhtml" not in sp


def test_bad_order_rejected(proj):
    b = rewrite(proj, lambda t: t + "\norder: [chapters, nonsense]\n")
    from seriousbooks_toolkit.build import Builder
    with pytest.raises(ConfigError):
        Builder(b).pages()


def test_reference_sections_author_edition_only(book, tmp_path):
    reader = names(build_epub(book, tmp_path / "r.epub").path)
    assert not any("ref_" in x for x in reader)
    author = build_epub(book, tmp_path / "a.epub", edition="author")
    n = names(author.path)
    for k in ("world_bible", "outline", "questions", "author_dramatis", "build_outs"):
        assert f"OEBPS/ref_{k}.xhtml" in n
    assert "OEBPS/ref_build_outs_02.xhtml" in n
    assert "Author Edition" in zipfile.ZipFile(author.path).read("OEBPS/title.xhtml").decode()


def test_reference_explicit_enable_in_reader_build(proj, tmp_path):
    b = rewrite(proj, lambda t: t.replace("  glossary: true", "  glossary: true\n  outline: true"))
    n = names(build_epub(b, tmp_path / "b.epub").path)
    assert "OEBPS/ref_outline.xhtml" in n and "OEBPS/ref_world_bible.xhtml" not in n


def test_parts_praise_and_images(proj, tmp_path):
    b = rewrite(proj, lambda t: t.replace("  glossary: true", "  glossary: true\n  praise: true"))
    r = build_epub(b, tmp_path / "b.epub")
    n = names(r.path)
    assert "OEBPS/part001.xhtml" in n and "OEBPS/praise.xhtml" in n and "OEBPS/maps.xhtml" in n
    assert any(x.startswith("OEBPS/images/img001") for x in n)
    assert 'alt="Hand-drawn' in zipfile.ZipFile(r.path).read("OEBPS/maps.xhtml").decode()


def test_licenses(proj, tmp_path):
    b = rewrite(proj, lambda t: t.replace("  holder: Sam Example", "  holder: Sam Example\n  license: cc-by-nc"))
    txt = zipfile.ZipFile(build_epub(b, tmp_path / "b.epub").path).read("OEBPS/copyright.xhtml").decode()
    assert "CC BY-NC 4.0" in txt and "All rights reserved" not in txt


def test_missing_config_fields():
    with pytest.raises(ConfigError):
        load_config("/nonexistent/book.yaml")


def test_kdp_check_clean(book, tmp_path):
    r = build_epub(book, tmp_path / "b.epub")
    assert [f for f in kdp.check_epub(str(r.path)) if f.level in ("error", "warn")] == []


def test_epubcheck_passes(book, tmp_path):
    if kdp.find_epubcheck() is None:
        pytest.skip("epubcheck/Java not available")
    for ed in ("reader", "author"):
        r = build_epub(book, tmp_path / f"{ed}.epub", edition=ed)
        res = kdp.run_epubcheck(str(r.path))
        assert res[0].level == "info" and "0 fatals / 0 errors / 0 warnings" in res[0].msg, res[0].msg


def test_epubcheck_png_cover_and_no_cover(proj, tmp_path):
    if kdp.find_epubcheck() is None:
        pytest.skip("epubcheck/Java not available")
    b = rewrite(proj, lambda t: t.replace("cover: cover/cover.jpg\n", ""))
    r = build_epub(b, tmp_path / "nc.epub")
    assert kdp.run_epubcheck(str(r.path))[0].level == "info"
