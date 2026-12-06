"""Accessibility metadata in the OPF and alt-text checks."""
from __future__ import annotations

import zipfile

import pytest

from seriousbooks_toolkit import kdp
from seriousbooks_toolkit.build import build_epub
from seriousbooks_toolkit.config import ConfigError
from tests.conftest import rewrite


def _opf(path) -> str:
    with zipfile.ZipFile(path) as z:
        return z.read("OEBPS/content.opf").decode()


def _add_image_chapter(proj, alt=""):
    import shutil
    shutil.copy(proj / "images" / "marrow-bay-map.jpg", proj / "chapters" / "map.jpg")
    (proj / "chapters" / "99-coda.md").write_text(f"# Coda\n\nThe gulls returned.\n\n![{alt}](map.jpg)\n", encoding="utf-8")


def test_default_metadata_present_and_epubcheck_clean(book, tmp_path):
    r = build_epub(book, tmp_path / "a.epub")
    opf = _opf(r.path)
    for needle in ('property="schema:accessMode">textual<', 'property="schema:accessModeSufficient">textual<',
                   'property="schema:accessibilityFeature">structuralNavigation<',
                   'property="schema:accessibilityFeature">tableOfContents<',
                   'property="schema:accessibilityHazard">none<', 'property="schema:accessibilitySummary">',
                   'property="dcterms:conformsTo" id="conf">EPUB Accessibility 1.1 - WCAG 2.1 Level AA<',
                   'property="a11y:certifiedBy" refines="#conf">'):
        assert needle in opf, needle
    assert "No known hazards." in opf
    assert not any(f.msg.startswith("accessibility") and f.level != "info" for f in kdp.check_epub(str(r.path)))
    assert not any(f.level == "error" for f in kdp.run_epubcheck(str(r.path)))


def test_missing_alt_text_warns_and_can_be_required(proj, tmp_path):
    _add_image_chapter(proj)
    b = rewrite(proj, lambda t: t)
    r = build_epub(b, tmp_path / "b.epub")
    assert any("have no alt text" in w and "map.jpg" in w for w in r.warnings)
    opf = _opf(r.path)
    assert "alternativeText" not in opf and "textual,visual" in opf
    assert any(f.level == "warn" and "no alt text" in f.msg for f in kdp.check_epub(str(r.path)))
    b = rewrite(proj, lambda t: t + "\naccessibility:\n  require_alt: true\n")
    with pytest.raises(ConfigError, match="require_alt"):
        build_epub(b, tmp_path / "c.epub")
    b = rewrite(proj, lambda t: t + "\nimage_alts:\n  map.jpg: A hand-drawn map of the bay\n")
    r = build_epub(b, tmp_path / "d.epub")
    assert not any("alt text" in w for w in r.warnings) and "alternativeText" in _opf(r.path)


def test_overrides_and_opt_out(proj, tmp_path):
    b = rewrite(proj, lambda t: t + '\naccessibility:\n  hazards: [flashing]\n  summary: "Read with care."\n  conforms_to: ""\n')
    opf = _opf(build_epub(b, tmp_path / "e.epub").path)
    assert "accessibilityHazard\">flashing<" in opf and "Read with care." in opf and "conformsTo" not in opf
    b = rewrite(proj, lambda t: t.replace("accessibility:", "old_a11y:") + "\naccessibility: false\n")
    r = build_epub(b, tmp_path / "f.epub")
    assert "schema:accessMode" not in _opf(r.path)
    assert any(f.level == "info" and "accessibility: no schema:accessMode" in f.msg for f in kdp.check_epub(str(r.path)))
    with pytest.raises(ConfigError, match="hazards"):
        rewrite(proj, lambda t: t.replace("accessibility: false", "accessibility: {hazards: [spooky]}"))
        build_epub(rewrite(proj, lambda t: t), tmp_path / "g.epub")
