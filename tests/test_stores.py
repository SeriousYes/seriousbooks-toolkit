"""Store presets (store: kdp | apple | kobo | google | d2d | generic)."""
from __future__ import annotations

import zipfile

import pytest

from seriousbooks_toolkit import kdp
from seriousbooks_toolkit.build import build_epub
from seriousbooks_toolkit.cli import main
from seriousbooks_toolkit.config import ConfigError, load_config
from tests.conftest import rewrite


def _opf(path) -> str:
    with zipfile.ZipFile(path) as z:
        return z.read("OEBPS/content.opf").decode()


def test_default_is_kdp_and_recorded(book, tmp_path):
    assert book.store == "kdp"
    r = build_epub(book, tmp_path / "a.epub")
    assert 'name="seriousbooks-toolkit:store" content="kdp"' in _opf(r.path)
    assert kdp.epub_store(kdp._opf(zipfile.ZipFile(r.path))[1]) == "kdp"


def test_unknown_store_is_rejected(proj):
    with pytest.raises(ConfigError, match="store must be one of"):
        rewrite(proj, lambda t: t + "\nstore: nook-ish\n")
    assert rewrite(proj, lambda t: t + "\nstore: Draft2Digital\n").store == "d2d"


def test_store_changes_output_name_and_links(proj, tmp_path):
    b = rewrite(proj, lambda t: t + "\nstore: apple\nauthor_links:\n  - {label: Amazon page, url: https://www.amazon.com/author/x}\n"
                "  - {label: Website, url: https://example.com}\n")
    from seriousbooks_toolkit.build import default_output
    assert default_output(b).name.endswith("_apple.epub")
    r = build_epub(b, tmp_path / "apple.epub")
    with zipfile.ZipFile(r.path) as z:
        links = z.read("OEBPS/links.xhtml").decode()
    assert "example.com" in links and "amazon.com" not in links
    assert any("author link(s) left out" in w for w in r.warnings)


def test_store_link_rules(tmp_path, proj):
    b = rewrite(proj, lambda t: t + "\nauthor_links:\n  - {label: Kobo page, url: https://www.kobo.com/x}\n")
    r = build_epub(b, tmp_path / "k.epub")
    assert any("KDP prohibits" in f.msg for f in kdp.check_epub(str(r.path)))           # kdp: kobo link is an error
    b.store = "kobo"
    r = build_epub(b, tmp_path / "k2.epub")
    msgs = [f.msg for f in kdp.check_epub(str(r.path))]
    assert not any("another eBook store" in m for m in msgs)                             # kobo: its own link is fine
    assert any(f.level == "warn" and "universal book link" in f.msg                      # d2d: any one-store link warns
               for f in kdp.check_epub(str(tmp_path / "k.epub"), "d2d"))
    b.store = "d2d"
    assert any("left out" in w for w in build_epub(b, tmp_path / "k3.epub").warnings)  # ...and the build leaves it out


def test_apple_fonts_metadata_passes_epubcheck(proj, tmp_path):
    b = rewrite(proj, lambda t: t + "\nstore: apple\ntypography:\n  theme: classic\n  body_font: eb-garamond\n")
    r = build_epub(b, tmp_path / "f.epub")
    opf = _opf(r.path)
    assert "font1" in opf
    assert 'property="ibooks:specified-fonts">true' in opf and "prefix=\"ibooks:" in opf
    res = kdp.run_epubcheck(str(r.path))
    assert not any(f.level == "error" for f in res), res


def test_cli_store_flags(proj, capsys):
    assert main(["build", str(proj), "--store", "google", "--no-version", "--no-snapshot"]) == 0
    out = capsys.readouterr().out
    assert "Google Play Books check:" in out and "_google.epub" in out
    assert main(["check", str(proj), "--store", "apple"]) in (0, 1)
    assert "Apple Books check:" in capsys.readouterr().out
