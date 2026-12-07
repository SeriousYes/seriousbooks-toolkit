"""Fixes from a real 33-chapter test build, plus the library and master-folder features. Invented content only."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import zipfile

import pytest
import yaml

from seriousbooks_toolkit import kdp, library, master, wordcount
from seriousbooks_toolkit.build import also_by_entries, build_epub
from seriousbooks_toolkit.cli import main
from seriousbooks_toolkit.config import ConfigError, load_config
from seriousbooks_toolkit.init import init_project


def mk(folder, title="Test Book", chapters=("# One\n\nAlpha beta gamma.\n",), **cfg):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "chapters").mkdir(exist_ok=True)
    for i, c in enumerate(chapters, 1):
        (folder / "chapters" / f"{i:02d}.md").write_text(c, encoding="utf-8")
    data = {"title": title, "author": "Ann Invented", "profile": False, **cfg}
    (folder / "book.yaml").write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return folder


def page(path, name):
    return zipfile.ZipFile(path).read(f"OEBPS/{name}").decode()


# ---- 1. placeholder chapter ----------------------------------------------------------------
def test_placeholder_skipped_with_warning_when_real_chapters_exist(tmp_path):
    root = init_project(tmp_path / "p", "Placeholder Test", "Ann Invented")
    (root / "chapters" / "02-real.md").write_text("# Real\n\nInvented words here.\n", encoding="utf-8")
    r = build_epub(load_config(root / "book.yaml", use_profile=False), tmp_path / "o.epub")
    assert any("placeholder" in w for w in r.warnings)
    z = zipfile.ZipFile(r.path)
    assert "Start writing here" not in "".join(z.read(n).decode() for n in z.namelist() if n.endswith(".xhtml"))
    assert len([n for n in z.namelist() if re.match(r"OEBPS/ch\d+\.xhtml", n)]) == 1


def test_placeholder_only_fails_build_and_check(tmp_path, capsys):
    root = init_project(tmp_path / "p", "Placeholder Test", "Ann Invented")
    assert main(["build", str(root), "--no-check", "--no-profile"]) == 2
    assert "placeholder" in capsys.readouterr().err
    assert main(["check", str(root), "--no-profile"]) == 2


def test_check_prints_placeholder_warning(tmp_path, capsys):
    root = init_project(tmp_path / "p", "Placeholder Test", "Ann Invented")
    (root / "chapters" / "02-real.md").write_text("# Real\n\nInvented words here.\n", encoding="utf-8")
    main(["check", str(root), "--no-profile"])
    assert "placeholder" in capsys.readouterr().out


# ---- 2. also by ----------------------------------------------------------------------------
def book_with(tmp_path, also, title="Lone Example", **kw):
    return load_config(mk(tmp_path / "b", title, also_by=also, **kw) / "book.yaml", use_profile=False)


def test_also_by_matches_series_prefix_and_punctuation(tmp_path):
    b = book_with(tmp_path, [{"title": "The Cycle: Lone Example"}, "LONE  example!", "Another One"])
    assert [e["title"] for e in also_by_entries(b)] == ["Another One"]


def test_also_by_matches_when_book_title_has_prefix(tmp_path):
    b = book_with(tmp_path, ["Lone Example", "Other"], title="The Cycle: Lone Example")
    assert [e["title"] for e in also_by_entries(b)] == ["Other"]


def test_also_by_series_groups_with_headings(tmp_path):
    also = [{"series": "Tide Cycle", "books": [{"title": "Two", "number": 2}, {"title": "One", "number": 1}, "Lone Example"]},
            {"title": "Loose Book"}, {"title": "Tail", "series": "Tide Cycle", "number": 3}]
    r = build_epub(book_with(tmp_path, also), tmp_path / "o.epub")
    h = page(r.path, "alsoby.xhtml")
    assert '<h2 class="series">Tide Cycle</h2>' in h and '<h2 class="series">Other books</h2>' in h
    assert h.index("<em>One</em>") < h.index("<em>Two</em>") < h.index("<em>Tail</em>") < h.index("Loose Book")
    assert "Lone Example" not in h.split("<h1>")[1].split("</h1>", 1)[1]


def test_also_by_flat_list_still_flat(tmp_path):
    r = build_epub(book_with(tmp_path, ["Alpha", {"title": "Beta", "url": "https://example.com/b"}]), tmp_path / "o.epub")
    h = page(r.path, "alsoby.xhtml")
    assert "<h2" not in h and "Alpha" in h and 'href="https://example.com/b"' in h


# ---- 3. copyright --------------------------------------------------------------------------
def copyright_html(tmp_path, **cr):
    b = load_config(mk(tmp_path / "c", "Legal Example", subtitle="A Subtitle", copyright=cr) / "book.yaml", use_profile=False)
    return page(build_epub(b, tmp_path / "c.epub").path, "copyright.xhtml")


def test_custom_text_with_copyright_line_not_duplicated(tmp_path):
    h = copyright_html(tmp_path, license="custom", year=2026, license_text="Copyright © 2026 Ann Invented. All rights reserved. Invented wording.")
    assert h.count("Copyright © 2026 Ann Invented") == 1 and "Invented wording." in h
    h2 = copyright_html(tmp_path, license="custom", license_text="(c) 2025 Ann Invented. Invented wording.")
    assert h2.count("Ann Invented.") == 1 and "Copyright &#169;" not in h2


def test_custom_text_without_copyright_line_gets_one(tmp_path):
    h = copyright_html(tmp_path, license="custom", year=2026, license_text="Invented terms only.")
    assert "Copyright &#169; 2026 Ann Invented." in h and "Invented terms only." in h


def test_all_rights_reserved_full_paragraph_and_override(tmp_path):
    h = copyright_html(tmp_path, year=2026)
    assert "retrieval system" in h and "prior written permission" in h
    h = copyright_html(tmp_path, license="all-rights-reserved", license_text="My exact invented paragraph.")
    assert "My exact invented paragraph." in h and "retrieval system" not in h
    h = copyright_html(tmp_path, license="cc0", license_text="Invented CC wording.")
    assert "Invented CC wording." in h and "creativecommons" not in h


def test_copyright_and_title_pages_have_h1_title_and_author(tmp_path):
    h = copyright_html(tmp_path, year=2026)
    assert '<h1 class="copyright-title">Copyright</h1>' in h and "Legal Example: A Subtitle" in h and "by Ann Invented" in h
    b = load_config(tmp_path / "c" / "book.yaml", use_profile=False)
    assert '<h1 class="book-title">Legal Example</h1>' in page(tmp_path / "c.epub", "title.xhtml")
    assert b.title == "Legal Example"


# ---- 4. project folders, epubcheck, cover extension ----------------------------------------
def test_commands_accept_project_folder(tmp_path, capsys):
    root = mk(tmp_path / "bk", "Folder Example", version="0.1.0")
    assert main(["build", str(root), "--no-check", "--no-profile"]) == 0
    assert main(["status", str(root), "--json", "--no-profile"]) == 0
    assert main(["bump", "minor", str(root)]) == 0 and "version: 0.2.0" in (root / "book.yaml").read_text()
    assert main(["check", str(root), "--no-profile"]) == 0
    assert main(["build", str(tmp_path / "empty-dir")]) == 2


def test_config_names_found_in_folder(tmp_path):
    d = mk(tmp_path / "x", "Name Example")
    (d / "book.yaml").rename(d / "seriousbooks.yml")
    assert load_config(d, use_profile=False).title == "Name Example"
    with pytest.raises(ConfigError):
        load_config(tmp_path / "nothing-here")


def test_check_epubcheck_missing_exits_nonzero(tmp_path, monkeypatch, capsys):
    root = mk(tmp_path / "bk", "Check Example")
    monkeypatch.setattr(kdp, "find_epubcheck", lambda: None)
    assert main(["check", str(root), "--epubcheck", "--no-profile"]) == 1
    assert "pip install" in capsys.readouterr().out
    assert main(["check", str(root), "--no-profile"]) == 0           # without the flag nothing changes
    assert kdp.run_epubcheck("x.epub")[0].level == "info"            # status/library keep a soft note


def test_check_strict_fails_on_warnings(tmp_path):
    root = mk(tmp_path / "bk", "Strict Example")                    # no cover: a KDP warning
    assert main(["check", str(root), "--no-profile"]) == 0
    assert main(["check", str(root), "--no-profile", "--strict"]) == 1


def test_cover_output_without_extension_gets_png(tmp_path):
    root = mk(tmp_path / "bk", "Cover Example")
    assert main(["cover", str(root), "--kind", "wrap", "--pages", "120", "-o", str(tmp_path / "wrap_art"), "--no-profile"]) == 0
    assert (tmp_path / "wrap_art.png").is_file() and not (tmp_path / "wrap_art").exists()
    assert main(["cover", str(root), "-o", str(tmp_path / "front"), "--no-profile"]) == 0
    assert (tmp_path / "front.jpg").is_file()


# ---- 5. one word counter -------------------------------------------------------------------
def test_count_words_definition():
    # Hyphenated compounds count as one word, the way Microsoft Word does.
    assert wordcount.count_words("Don't stop-gap it \u2014 well-known, 3 times; yes--no") == 8
    assert wordcount.count_words("state-of-the-art") == 1
    assert wordcount.count_words("well\u2010known well\u2011known well\u00adknown") == 3  # Unicode / nb / soft hyphen
    assert wordcount.count_words(wordcount._plain_body("a well-<em>known</em> idea")) == 3
    assert wordcount.count_words("* * *") == 0


def test_word_counts_agree_everywhere(tmp_path, capsys):
    ch1 = "# Title Words Excluded\n\nOne two *three* [four](http://x.example) don't five.\n\n* * *\n\n**Six** seven&nbsp;eight.\n"
    root = mk(tmp_path / "bk", "Count Example", chapters=(ch1, "# Two\n\nNine ten eleven.\n"), version="1.0.0",
              front_note="ignored")
    (root / "front").mkdir()
    (root / "front" / "foreword.md").write_text("Foreword words that must not count at all.\n", encoding="utf-8")
    book = load_config(root / "book.yaml", use_profile=False)
    total, rows = wordcount.book_words(book)
    assert total == 12 and [r["words"] for r in rows] == [9, 3]
    from seriousbooks_toolkit.review import run_review
    assert "12 words" in run_review(book, {"repeats"})[0]
    from seriousbooks_toolkit.status import project_status
    assert project_status(book)["word_count"] == 12
    assert main(["build", str(root), "--no-check", "--no-profile"]) == 0
    assert "about 12 words" in (root / "CHANGELOG.md").read_text()
    assert main(["history", str(root), "--no-profile"]) == 0
    assert re.search(r"\|\s*12\s*\|", capsys.readouterr().out)
    snap = json.loads(sorted((root / "snapshots").glob("rev-*.json"))[-1].read_text())
    assert snap["total_words"] == 12


def test_word_count_skips_placeholder_and_disabled_interludes(tmp_path):
    root = init_project(tmp_path / "p", "W", "A")
    (root / "chapters" / "02.md").write_text("# Real\n\nOne two three.\n", encoding="utf-8")
    (root / "chapters" / "03-interlude.md").write_text("# Int\n\nFour five.\n", encoding="utf-8")
    assert wordcount.book_words(load_config(root / "book.yaml", use_profile=False))[0] == 5
    (root / "book.yaml").write_text((root / "book.yaml").read_text() + "\nsections:\n  interludes: false\n", encoding="utf-8")
    assert wordcount.book_words(load_config(root / "book.yaml", use_profile=False))[0] == 3


# ---- smaller fixes -------------------------------------------------------------------------
def test_dc_title_is_title_only_with_subtitle_refined(tmp_path):
    b = load_config(mk(tmp_path / "bk", "Main Title", subtitle="The Sub") / "book.yaml", use_profile=False)
    opf = zipfile.ZipFile(build_epub(b, tmp_path / "o.epub").path).read("OEBPS/content.opf").decode()
    assert ">Main Title</dc:title>" in opf and ">The Sub</dc:title>" in opf and "Main Title: The Sub" not in opf
    assert 'refines="#t-sub" property="title-type">subtitle<' in opf and 'refines="#t-main" property="title-type">main<' in opf


def test_epubcheck_on_new_markup(tmp_path):
    if not kdp.find_epubcheck():
        pytest.skip("epubcheck not installed")
    b = load_config(mk(tmp_path / "bk", "Valid Example", subtitle="Sub",
                       also_by=[{"series": "S", "books": [{"title": "X", "number": 1}]}, "Y"],
                       copyright={"license": "custom", "license_text": "Copyright © 2026 Ann Invented. Invented."}) / "book.yaml", use_profile=False)
    res = kdp.run_epubcheck(str(build_epub(b, tmp_path / "o.epub").path))
    assert res[0].level == "info", res[0].msg


def test_wrap_cover_uses_front_cover_art_by_default(tmp_path, capsys):
    from PIL import Image
    root = mk(tmp_path / "bk", "Art Example")
    Image.new("RGB", (800, 1280), (200, 30, 30)).save(root / "front.jpg", "JPEG")
    (root / "book.yaml").write_text((root / "book.yaml").read_text() + "cover: front.jpg\n", encoding="utf-8")
    assert main(["cover", str(root), "--kind", "wrap", "--pages", "120", "-o", str(tmp_path / "w1"), "--no-profile"]) == 0
    assert "front cover art" in capsys.readouterr().out
    assert main(["cover", str(root), "--kind", "wrap", "--pages", "120", "-o", str(tmp_path / "w2"), "--no-profile", "--no-art"]) == 0
    a, b = Image.open(tmp_path / "w1.png").convert("RGB"), Image.open(tmp_path / "w2.png").convert("RGB")
    px = (int(a.width * 0.8), int(a.height * 0.1))     # upper part of the front panel
    assert a.getpixel(px)[0] > b.getpixel(px)[0] + 40


def test_generated_cover_is_not_reused_as_art(tmp_path, capsys):
    root = mk(tmp_path / "bk", "Gen Example")
    assert main(["cover", str(root), "--no-profile"]) == 0
    (root / "book.yaml").write_text((root / "book.yaml").read_text() + "cover: cover/cover.jpg\n", encoding="utf-8")
    assert main(["cover", str(root), "--kind", "wrap", "--pages", "100", "--no-profile"]) == 0
    assert "front cover art" not in capsys.readouterr().out


def test_cover_ratio_warning_says_how_to_fix():
    from PIL import Image
    import io
    buf = io.BytesIO()
    Image.new("RGB", (1000, 1200)).save(buf, "JPEG")
    findings = list(kdp.check_cover(buf.getvalue(), buf.tell()))
    hit = next(f for f in findings if f.fix == "cover-ratio" or "shorter than KDP" in f.msg)
    msg = hit.msg
    assert hit.level == "warn" and hit.fix == "cover-ratio"
    assert "1000 x 1200 px" in msg and "width x height" in msg
    assert "1600 px wide by 2560 px tall" in msg and "1.6 times the width" in msg
    assert "1600 x 2560" in msg and "Cover page" in msg
    assert "2560x1600" not in msg and "seriousbooks cover" not in msg


# ---- library -------------------------------------------------------------------------------
def make_library(root, n=3):
    for i in range(1, n + 1):
        mk(root / "series-a" / f"book-{i}", f"Series A Book {i}", chapters=(f"# C\n\nWord one two {i}.\n",),
           series="Series A", number=n + 1 - i, status="drafting" if i % 2 else "published")
    mk(root / "solo", "Zed Solo", chapters=("# C\n\nSolo words.\n",), status="review")
    mk(root / "no-series-first", "Aardvark Alone")
    # things that must be skipped
    mk(root / "series-a" / "book-1" / "output" / "stray", "Stray Inside Output")
    mk(root / ".git" / "hidden", "Hidden Book")
    (root / "broken").mkdir()
    (root / "broken" / "book.yaml").write_text("title: [unclosed", encoding="utf-8")


def test_library_scan_schema_sort_and_skips(tmp_path):
    make_library(tmp_path)
    lib = library.scan(tmp_path)
    assert lib["schema"] == "seriousbooks-library/1" and lib["totals"]["books"] == 6
    titles = [b["title"] for b in lib["books"]]
    assert "Stray Inside Output" not in titles and "Hidden Book" not in titles
    a = [b for b in lib["books"] if b["series"] == "Series A"]
    assert [b["number"] for b in a] == [1, 2, 3]                         # sorted by number within the series
    assert lib["books"][-1]["series"] == "" and lib["series"] == ["Series A"]   # unseries books last
    book = next(b for b in lib["books"] if b["title"] == "Zed Solo")
    assert book["status"] == "review" and book["words"] == 2 and book["chapters"] == 1 and book["last_build"] is None
    assert set(book) >= {"title", "subtitle", "series", "number", "author", "path", "chapters", "words", "last_build", "check", "status", "serial", "is_project"}
    bad = next(b for b in lib["books"] if b["title"] == "broken")
    assert bad["status"] == "config problem" and bad["problem"]
    assert "config problem" != bad["problem"] and bad["problem"] in library.render_text(lib)
    assert lib["totals"]["by_status"]["review"] == 1
    assert library.scan(tmp_path)["books"] == lib["books"]


def test_library_reports_last_build_and_check(tmp_path):
    root = mk(tmp_path / "lib" / "b1", "Built Example", version="1.0.0", status="published")
    assert main(["build", str(root), "--no-check", "--no-profile", "--edition", "author"]) == 0
    e = library.scan(tmp_path / "lib")["books"][0]
    assert e["last_build"]["edition"] == "author" and e["last_build"]["built"].count(":") >= 2
    assert e["check"]["status"] in ("pass", "warn") and e["check"]["epubcheck"] == "not run" and e["version"] == "1.0.0"


def test_library_serial_schedule_included(tmp_path):
    mk(tmp_path / "s", "Serial Example", serial={"schedule": {"days": ["mon"], "time": "09:00", "start": "2030-01-07"}})
    assert library.scan(tmp_path)["books"][0]["serial"]["drafted"] == 1


def test_library_also_by_lists_non_projects(tmp_path):
    mk(tmp_path / "p" / "one", "Tide: Real Book", series="Tide", number=1)
    also = library.load_also_by_file(_write(tmp_path / "also.yaml", [
        {"series": "Tide", "books": [{"title": "Real Book", "number": 1}, {"title": "Future Book", "number": 2, "status": "planned"}]},
        {"title": "Lone Wolf"}]))
    lib = library.scan(tmp_path / "p", also)
    t = [(b["title"], b["status"], b["is_project"]) for b in lib["books"]]
    assert ("Future Book", "not a toolkit project", False) in t and ("Lone Wolf", "not a toolkit project", False) in t
    assert sum(1 for b in lib["books"] if "Real Book" in b["title"]) == 1            # no duplicate for an actual project
    fb = next(b for b in lib["books"] if b["title"] == "Future Book")
    assert fb["series"] == "Tide" and fb["number"] == 2 and fb["listed_status"] == "planned" and fb["words"] is None


def _write(path, data):
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def test_library_cli_json_and_text(tmp_path, capsys):
    make_library(tmp_path)
    (tmp_path / "also.json").write_text(json.dumps([{"title": "Planned Only", "series": "Series A", "number": 9}]), encoding="utf-8")
    assert main(["library", str(tmp_path), "--json", "--also-by", str(tmp_path / "also.json")]) == 0
    data = json.loads(capsys.readouterr().out)
    assert any(b["title"] == "Planned Only" for b in data["books"])
    assert main(["library", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "== Series A ==" in out and "Zed Solo" in out
    assert main(["library", str(tmp_path / "missing")]) == 2


def test_library_handles_sixty_plus_books_fast(tmp_path):
    import time
    for i in range(65):
        mk(tmp_path / f"s{i % 5}" / f"b{i}", f"Bulk Book {i}", chapters=("# C\n\n" + "word " * 200 + "\n",) * 6, series=f"S{i % 5}", number=i)
    t = time.time()
    lib = library.scan(tmp_path)
    assert lib["totals"]["projects"] == 65 and lib["totals"]["words"] == 65 * 1200
    assert time.time() - t < 20


# ---- master folder ---------------------------------------------------------------------------
def make_master(root):
    m = root / "_master"
    (m / "pages").mkdir(parents=True)
    (m / "author.yaml").write_text(yaml.safe_dump({
        "legal_name": "Quinn Invented", "pen_name": "Q. Invented", "bio": "Q. Invented is a made-up author.", "website": "https://example.com/q",
        "social": {"x": "@qinvented"}}), encoding="utf-8")
    (m / "copyright.md").write_text("Copyright © 2026 Quinn Invented. Exact invented wording.\n", encoding="utf-8")
    (m / "also-by.yaml").write_text(yaml.safe_dump([{"series": "Cycle", "books": [{"title": "Book One", "number": 1}, {"title": "Book Two", "number": 2}]},
                                                    {"title": "Standalone Thing"}]), encoding="utf-8")
    (m / "ai-usage.yaml").write_text(yaml.safe_dump({"level": "human", "uses": ["spellcheck"]}), encoding="utf-8")
    (m / "defaults.yaml").write_text("publisher: Invented Press\n", encoding="utf-8")
    (m / "pages" / "about-the-author.md").write_text("# About Q\n\nShared invented bio page.\n", encoding="utf-8")
    (m / "pages" / "news.md").write_text("# Newsletter\n\nShared invented newsletter note.\n", encoding="utf-8")
    return m


def test_master_discovered_and_merged_book_wins(tmp_path):
    make_master(tmp_path)
    b = load_config(mk(tmp_path / "bk" / "one", "Book One", profile=True, copyright={"holder": "Custom Holder"}) / "book.yaml")
    assert b.master_dir == (tmp_path / "_master").resolve()
    assert b.data["publisher"] == "Invented Press" and b.data["copyright"]["holder"] == "Custom Holder"   # book wins
    assert b.data["copyright"]["license_text"].startswith("Copyright © 2026 Quinn Invented")              # master fills the rest
    assert b.data["ai_disclosure"]["level"] == "human"
    b2 = load_config(mk(tmp_path / "bk" / "two", "Book Two", author="Own Author Name", publisher="Book Press",
                        ai_disclosure={"level": "assisted"}) / "book.yaml")
    assert b2.author == "Own Author Name" and b2.data["publisher"] == "Book Press"
    assert b2.data["ai_disclosure"] == {"level": "assisted", "uses": ["spellcheck"]}                     # deep merge
    assert b2.data["author_links"][0]["url"] == "https://example.com/q"


def test_master_author_name_fills_missing_author(tmp_path):
    make_master(tmp_path)
    d = mk(tmp_path / "bk", "No Author")
    cfg = yaml.safe_load((d / "book.yaml").read_text())
    cfg.pop("author")
    (d / "book.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    assert load_config(d).author == "Q. Invented"


def test_master_epub_inherits_pages_also_by_and_copyright(tmp_path):
    make_master(tmp_path)
    d = mk(tmp_path / "bk" / "one", "Cycle: Book One", sections={"ai_disclosure": True}, afterword={"page": "news"})
    r = build_epub(load_config(d / "book.yaml"), tmp_path / "o.epub")
    ab = page(r.path, "alsoby.xhtml")
    assert "Book Two" in ab and "Standalone Thing" in ab and ">Book One<" not in ab and "<em>Book One</em>" not in ab
    cr = page(r.path, "copyright.xhtml")
    assert cr.count("Quinn Invented") == 1 and "Exact invented wording." in cr
    assert "Shared invented bio page." in page(r.path, "about_author.xhtml")      # by name, auto: about_author -> about-the-author.md
    assert "Shared invented newsletter note." in page(r.path, "afterword.xhtml")  # explicit page: reference
    assert "AI Usage" in page(r.path, "ai_disclosure.xhtml")


def test_master_page_reference_error_is_clear(tmp_path):
    make_master(tmp_path)
    d = mk(tmp_path / "bk", "Err", afterword={"page": "does-not-exist"})
    with pytest.raises(ConfigError, match="does-not-exist"):
        build_epub(load_config(d / "book.yaml"), tmp_path / "o.epub")


def test_master_precedence_explicit_env_profile(tmp_path, monkeypatch):
    make_master(tmp_path)
    other = tmp_path / "elsewhere"
    other.mkdir()
    (other / "defaults.yaml").write_text("publisher: Elsewhere Press\n", encoding="utf-8")
    d = mk(tmp_path / "bk", "Prec")
    assert load_config(d / "book.yaml").data["publisher"] == "Invented Press"           # discovered _master
    from seriousbooks_toolkit import profile
    profile.save_profile({"master": str(other)})
    assert load_config(d / "book.yaml").data["publisher"] == "Elsewhere Press"          # setup profile beats discovery
    third = tmp_path / "third"
    third.mkdir()
    (third / "defaults.yaml").write_text("publisher: Env Press\n", encoding="utf-8")
    monkeypatch.setenv("SERIOUSBOOKS_MASTER", str(third))
    assert load_config(d / "book.yaml").data["publisher"] == "Env Press"                # env beats profile
    cfg = yaml.safe_load((d / "book.yaml").read_text())
    cfg["master"] = "../elsewhere"
    (d / "book.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    assert load_config(d / "book.yaml").data["publisher"] == "Elsewhere Press"          # book.yaml beats env
    cfg["master"] = False
    (d / "book.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    assert "publisher" not in load_config(d / "book.yaml").data                           # master: false opts out
    cfg["master"] = "nope"
    (d / "book.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    with pytest.raises(ConfigError, match="master folder not found"):
        load_config(d / "book.yaml")


def test_master_init_seeds_from_profile_and_never_overwrites(tmp_path, capsys):
    from seriousbooks_toolkit import profile
    assert main(["master", "init", str(tmp_path / "m1")]) == 0
    assert "Jordan Example" in (tmp_path / "m1" / "author.yaml").read_text()          # invented template
    profile.save_profile({"legal_name": "Seeded Name", "license": "cc0", "social": {"x": "@seeded"}})
    assert main(["master", "init", str(tmp_path / "m2")]) == 0
    assert "Seeded Name" in (tmp_path / "m2" / "author.yaml").read_text() and "cc0" in (tmp_path / "m2" / "copyright.yaml").read_text()
    (tmp_path / "m2" / "author.yaml").write_text("legal_name: Edited\n", encoding="utf-8")
    main(["master", "init", str(tmp_path / "m2")])
    assert (tmp_path / "m2" / "author.yaml").read_text() == "legal_name: Edited\n"
    for f in ("also-by.yaml", "ai-usage.yaml", "typography.yaml", "defaults.yaml", "pages/about-the-author.md"):
        assert (tmp_path / "m1" / f).is_file()


def test_master_link_and_show(tmp_path, capsys):
    m = make_master(tmp_path / "shared")
    d = mk(tmp_path / "elsewhere" / "bk", "Link Me", publisher="Mine")
    assert load_config(d / "book.yaml").master_dir is None
    assert main(["master", "link", str(d), str(m)]) == 0
    assert "master: " in (d / "book.yaml").read_text() and load_config(d / "book.yaml").master_dir == m.resolve()
    assert main(["master", "link", str(d), str(m)]) == 0 and (d / "book.yaml").read_text().count("master:") == 1
    capsys.readouterr()
    assert main(["master", "show", str(d)]) == 0
    out = capsys.readouterr().out
    assert "publisher: Mine   [book]" in out and "copyright.license: custom   [master]" in out and "Master folder:" in out
    assert main(["master", "show", str(d), "--json"]) == 0
    j = json.loads(capsys.readouterr().out)
    assert j["values"]["publisher"] == {"value": "Mine", "from": "book"} and j["values"]["author_links"]["from"] == "master"


def test_library_also_by_defaults_to_master(tmp_path):
    make_master(tmp_path)
    mk(tmp_path / "bk" / "one", "Cycle: Book One", series="Cycle", number=1)
    from seriousbooks_toolkit import master as mst
    also = mst.load_also_by(mst.find_master(tmp_path)) or None
    lib = library.scan(tmp_path, also)
    t = {b["title"]: b for b in lib["books"]}
    assert t["Book Two"]["status"] == "not a toolkit project" and t["Standalone Thing"]["series"] == ""
    assert lib["master"] == str((tmp_path / "_master").resolve())


def test_library_cli_uses_master_also_by(tmp_path, capsys):
    make_master(tmp_path)
    mk(tmp_path / "bk" / "one", "Book One")
    assert main(["library", str(tmp_path), "--json"]) == 0
    assert "Book Two" in [b["title"] for b in json.loads(capsys.readouterr().out)["books"]]


def test_shipped_library_demo(tmp_path, capsys):
    from pathlib import Path
    demo = Path(__file__).resolve().parent.parent / "examples" / "library-demo"
    lib = library.scan(demo)
    assert lib["totals"]["projects"] == 3 and lib["master"].endswith("_master")
    ember = demo / "tidewater" / "two-the-ember-tide"
    b = load_config(ember)
    assert b.author == "R. Sample" and b.master_dir.name == "_master"
    r = build_epub(b, tmp_path / "o.epub")
    assert "The Glass Harbour" in page(r.path, "alsoby.xhtml") and "The Ember Tide" not in page(r.path, "alsoby.xhtml").split("</h1>")[1]


# ---- GUI: library and master -----------------------------------------------------------------
def test_gui_library_and_master(tmp_path):
    from test_modules import _gui
    make_library(tmp_path / "lib")
    make_master(tmp_path / "lib")
    httpd, base, token, call = _gui(tmp_path)
    try:
        code, body = call("/api/library", {"root": str(tmp_path / "lib")})
        lib = json.loads(body)
        assert code == 200 and lib["totals"]["projects"] == 6
        assert json.loads(call("/api/library")[1])["root"] == str((tmp_path / "lib").resolve())     # root remembered
        assert call("/api/library", {"root": str(tmp_path / "nope")})[0] == 400
        proj = next(b for b in lib["books"] if b["title"] == "Zed Solo")["path"]
        assert call("/api/projects/add", {"path": proj})[0] == 200
        assert json.loads(call("/api/status?path=" + proj)[1])["title"] == "Zed Solo"
        assert call("/api/settings", {"path": proj, "data": {**json.loads(call("/api/settings?path=" + proj)[1]), "subtitle": "Via GUI"}})[0] == 200
        m = json.loads(call("/api/master")[1])
        assert m["exists"] and "author.yaml" in m["files"] and "about-the-author" in m["pages"]
        libm = str((tmp_path / "lib" / "_master").resolve())
        assert call("/api/master", {"action": "save", "dir": libm, "name": "defaults.yaml", "text": "publisher: Saved Press\n"})[0] == 200
        assert "Saved Press" in (tmp_path / "lib" / "_master" / "defaults.yaml").read_text()
        assert call("/api/master", {"action": "save", "dir": libm, "name": "defaults.yaml", "text": "a: [unclosed"})[0] == 400
        assert call("/api/master", {"action": "save", "dir": libm, "name": "../evil.yaml", "text": "x: 1"})[0] == 400
        assert call("/api/master", {"action": "save", "dir": libm, "page": 1, "name": "../evil", "text": "x"})[0] == 400
        assert call("/api/master", {"action": "save", "dir": libm, "page": 1, "name": "new-page", "text": "# Hi\n\nThere.\n"})[0] == 200
        assert (tmp_path / "lib" / "_master" / "pages" / "new-page.md").is_file()
        assert call("/api/master", {"action": "init", "dir": str(tmp_path / "fresh-master")})[0] == 200
        assert (tmp_path / "fresh-master" / "author.yaml").is_file()
        assert call("/api/master", {"action": "use", "dir": str(tmp_path / "fresh-master")})[0] == 200
        from seriousbooks_toolkit import profile
        assert profile.load_profile()["master"] == str((tmp_path / "fresh-master").resolve())
        page_html = call("/")[1].decode()
        assert "Master settings" in page_html and "Library" in page_html
    finally:
        httpd.shutdown()


# ---- print PDF front matter (v0.2.1 regression) --------------------------------

def pdf_text(path):
    """Extract layout text from a print PDF. Skips if Poppler is not installed."""
    exe = shutil.which("pdftotext")
    if not exe:
        pytest.skip("pdftotext (Poppler) is not installed")
    return subprocess.check_output(
        [exe, "-enc", "UTF-8", "-layout", str(path), "-"],
        text=True,
        encoding="utf-8",
    )


def test_print_front_matter_title_and_page_count(tmp_path):
    """Title is on page 1; copyright heading + AI usage share a page; page count is stable.

    Uses ReportLab's bundled Vera so the count does not depend on which system fonts are installed.
    """
    import reportlab
    from seriousbooks_toolkit.print import build_print_pdf

    vera = Path(reportlab.__file__).parent / "fonts"
    fonts = {k: str(vera / n) for k, n in (
        ("regular", "Vera.ttf"), ("bold", "VeraBd.ttf"),
        ("italic", "VeraIt.ttf"), ("bolditalic", "VeraBI.ttf"))}
    para = "The invented keeper walked the invented shore at dusk, counting the bells. " * 6
    body = "\n\n".join(para for _ in range(16))
    chapters = tuple(f"# Chapter {i}\n\n{body}\n" for i in range(1, 9))
    root = mk(tmp_path / "harbour", "The Harbour Bell", chapters=chapters,
              subtitle="An Invented Tale",
              copyright={"year": 2026, "holder": "Ann Invented", "lines": [
                  "This is a work of fiction. Names, places and events are invented.",
                  "First edition. This invented wording stands in for a longer notice the author might add.",
              ]},
              dedication="For every invented reader who keeps a light on.",
              sections={"ai_disclosure": True},
              ai_disclosure={"level": "assisted", "uses": ["spellcheck", "brainstorming"],
                             "contributions": ["concept", "plot", "characters", "drafting", "revision", "approval"],
                             "tools": ["A grammar checker"],
                             "note": "Every invented word in this sample was reviewed and approved by its author."},
              print={"trim": "6x9", "paper": "white", "chapters_start_recto": True, "fonts": fonts})
    book = load_config(root / "book.yaml", use_profile=False)
    r = build_print_pdf(book, tmp_path / "harbour.pdf")
    assert r["pages"] in (38, 39)  # 39 if AI Usage needs its own page after a tight copyright
    text = pdf_text(tmp_path / "harbour.pdf")
    pages = [" ".join(p.split()) for p in text.split("\f")]
    page1 = pages[0]
    assert "The Harbour Bell" in page1 and "An Invented Tale" in page1 and "Ann Invented" in page1
    # Title must not be missing (the v0.2.0 bug left only the subtitle and author on page 1)
    assert not page1.startswith("An Invented Tale")
    cr = next(i for i, p in enumerate(pages) if "COPYRIGHT" in p)
    ai = next(i for i, p in enumerate(pages) if "AI Usage" in p)
    assert "Copyright © 2026 Ann Invented" in pages[cr]
    assert ai in (cr, cr + 1)
    if ai == cr + 1:
        assert "AI Usage" not in pages[cr] and len(pages[ai].split()) > 20


def test_print_ai_usage_moves_whole_if_it_does_not_fit(tmp_path):
    """If copyright + AI Usage do not fit on one page, the whole AI Usage block starts on the next page."""
    import reportlab
    from seriousbooks_toolkit.print import build_print_pdf

    vera = Path(reportlab.__file__).parent / "fonts"
    fonts = {k: str(vera / n) for k, n in (
        ("regular", "Vera.ttf"), ("bold", "VeraBd.ttf"),
        ("italic", "VeraIt.ttf"), ("bolditalic", "VeraBI.ttf"))}
    # Enough copyright lines that a multi-paragraph AI Usage page cannot share the verso.
    lines = [f"Invented publisher notice line {i} about rights, territory, and editions." for i in range(1, 8)]
    note = " ".join(f"Invented disclosure sentence {i} describing how the author directed the work." for i in range(1, 16))
    root = mk(tmp_path / "overflow", "The Overflow Example", chapters=("# One\n\n" + ("Invented body text. " * 80) + "\n",),
              subtitle="A Long Front Matter",
              copyright={"year": 2026, "holder": "Ann Invented", "lines": lines},
              dedication="For the invented reader.",
              sections={"ai_disclosure": True},
              ai_disclosure={"level": "cowritten",
                             "uses": ["brainstorming", "line_editing", "continuity", "formatting", "spellcheck"],
                             "contributions": ["concept", "plot", "characters", "drafting", "revision", "approval"],
                             "tools": ["An invented assistant"],
                             "note": note},
              print={"trim": "6x9", "paper": "white", "chapters_start_recto": True, "fonts": fonts})
    r = build_print_pdf(load_config(root / "book.yaml", use_profile=False), tmp_path / "overflow.pdf")
    assert r["pages"] >= 24
    text = pdf_text(tmp_path / "overflow.pdf")
    pages = [" ".join(p.split()) for p in text.split("\f")]
    assert "The Overflow Example" in pages[0]
    cr = next(i for i, p in enumerate(pages) if "COPYRIGHT" in p)
    ai = next(i for i, p in enumerate(pages) if "AI Usage" in p)
    # Copyright itself still fits on one page; AI Usage does not fit in the leftover space
    assert "Invented publisher notice line 7" in pages[cr]
    assert ai == cr + 1 and "AI Usage" not in pages[cr]
    assert pages[ai].startswith("AI Usage") or "AI Usage" in pages[ai][:40]
    assert "Invented disclosure sentence 1" in pages[ai] and "Invented disclosure sentence 15" in pages[ai]
    assert len(pages[ai].split()) > 40  # the whole block, not one leftover sentence


# ---- 0.2.3: fences, title matching, exclude, master notice, follow dedupe -------------------
def test_bare_fence_in_chapter_builds(tmp_path):
    d = mk(tmp_path / "fence", "Fence Book", chapters=("# One\n\nA line.\n\n```\nbare fence body\n```\n\nAfter the fence.\n",))
    r = build_epub(load_config(d / "book.yaml", use_profile=False), tmp_path / "f.epub")
    h = page(r.path, "ch001.xhtml")
    assert "bare fence body" in h and "After the fence" in h


def test_also_by_shared_subtitle_keeps_siblings(tmp_path):
    titles = [f"Harbour {n}: A Tide Romance" for n in ("One", "Two", "Three", "Four", "Five")]
    b = book_with(tmp_path, titles, title="Harbour Two: A Tide Romance")
    kept = [e["title"] for e in also_by_entries(b)]
    assert kept == [t for t in titles if t != "Harbour Two: A Tide Romance"]


def test_also_by_still_matches_unique_colon_tail(tmp_path):
    b = book_with(tmp_path, [{"title": "The Cycle: Lone Example"}, "Another One"], title="Lone Example")
    assert [e["title"] for e in also_by_entries(b)] == ["Another One"]


def test_library_matches_full_title_not_shared_subtitle(tmp_path):
    titles = [f"Harbour {n}: A Tide Romance" for n in ("One", "Two", "Three", "Four", "Five")]
    root = tmp_path / "lib"
    for i, t in enumerate(titles, 1):
        mk(root / f"h{i}", t, series="Harbour", number=i)
    also = [{"title": t, "series": "Harbour", "number": i} for i, t in enumerate(titles, 1)]
    lib = library.scan(root, also)
    books = [b for b in lib["books"] if b["is_project"]]
    assert len(lib["books"]) == 5 and len(books) == 5
    assert {b["title"] for b in books} == set(titles)
    assert all(b["series"] == "Harbour" for b in books)


def test_library_exclude_and_ignore_marker(tmp_path, capsys):
    mk(tmp_path / "keep" / "book", "Keep Book")
    mk(tmp_path / "toolkit-test" / "book", "Test Copy")
    ignored = mk(tmp_path / "other" / "ignored-book", "Ignored Book")
    (ignored / ".seriousbooks-ignore").write_text("", encoding="utf-8")
    lib = library.scan(tmp_path, exclude=["toolkit-test"])
    assert {b["title"] for b in lib["books"] if b["is_project"]} == {"Keep Book"}
    # marker alone, no exclude, still skips that folder
    lib2 = library.scan(tmp_path)
    assert "Ignored Book" not in {b["title"] for b in lib2["books"]}
    assert "Test Copy" in {b["title"] for b in lib2["books"]}
    assert main(["library", str(tmp_path), "--exclude", "toolkit-test", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert {b["title"] for b in data["books"] if b["is_project"]} == {"Keep Book"}


def test_inherited_master_notice_on_status_and_build(tmp_path, capsys):
    make_master(tmp_path)
    d = mk(tmp_path / "novel", "Notice Book")
    assert main(["status", str(d), "--json"]) == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    master_path = str((tmp_path / "_master").resolve())
    assert data["master"] == master_path and data["master_inherited"] is True
    assert master_path in captured.err and "master: false" in captured.err
    capsys.readouterr()
    assert main(["build", str(d), "--no-check", "--no-snapshot"]) == 0
    err = capsys.readouterr().err
    assert master_path in err and "master: false" in err
    # explicit master: in book.yaml: no notice
    cfg = yaml.safe_load((d / "book.yaml").read_text())
    cfg["master"] = str(tmp_path / "_master")
    (d / "book.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    capsys.readouterr()
    assert main(["status", str(d), "--json"]) == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["master_inherited"] is False and "master: false" not in captured.err
    cfg["master"] = False
    (d / "book.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")
    capsys.readouterr()
    assert main(["status", str(d), "--json"]) == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["master"] is None and "master: false" not in captured.err


def test_follow_page_dedupes_social_and_custom_links(tmp_path):
    from seriousbooks_toolkit.profile import author_links
    profile = {
        "website": "https://example.com/ann",
        "social": {"x": "https://x.com/anninvented"},
        "custom_links": [
            {"label": "X (again)", "url": "https://x.com/anninvented"},
            {"label": "X slash", "url": "https://x.com/anninvented/"},
            {"label": "Ko-fi", "url": "https://ko-fi.com/anninvented"},
        ],
    }
    urls = [i["url"] for i in author_links(profile)]
    assert urls.count("https://x.com/anninvented") == 1
    assert "https://x.com/anninvented/" not in urls
    assert "https://ko-fi.com/anninvented" in urls
    m = tmp_path / "_master"
    m.mkdir()
    (m / "author.yaml").write_text(yaml.safe_dump({
        "pen_name": "Ann Invented",
        "website": "https://example.com/ann",
        "social": {"x": "https://x.com/anninvented"},
        "custom_links": [
            {"label": "X (again)", "url": "https://x.com/anninvented"},
            {"label": "Ko-fi", "url": "https://ko-fi.com/anninvented"},
        ],
    }), encoding="utf-8")
    d = mk(tmp_path / "novel", "Link Book", master=str(m))
    r = build_epub(load_config(d / "book.yaml"), tmp_path / "l.epub")
    h = page(r.path, "links.xhtml")
    assert h.count("https://x.com/anninvented") == 1
    assert h.count("https://ko-fi.com/anninvented") == 1
    assert h.count("https://example.com/ann") == 1

