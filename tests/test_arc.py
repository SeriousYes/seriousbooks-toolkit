"""Advance Reader Copies (build --arc)."""
from __future__ import annotations

import zipfile

from seriousbooks_toolkit import arc, kdp
from seriousbooks_toolkit.build import build_epub
from seriousbooks_toolkit.cli import main


def _read(path, name):
    with zipfile.ZipFile(path) as z:
        return z.read(name).decode()


def test_arc_notice_watermark_identifier_and_name(book, tmp_path):
    cfg = arc.settings(book, "Pat Reviewer", watermark=True)
    r = build_epub(book, arc=cfg)
    assert r.path.name.endswith("_ARC_Pat-Reviewer.epub") and r.path.parent.name == "output"
    opf = _read(r.path, "OEBPS/content.opf")
    spine = opf.split("<spine")[1]
    assert spine.index('idref="arc"') < spine.index('idref="ch001"')
    if 'idref="cover"' in spine:
        assert spine.index('idref="cover"') < spine.index('idref="arc"')
    notice = _read(r.path, "OEBPS/arc.xhtml")
    assert "Advance Reader Copy \u2014 not for sale" in notice and "Prepared for Pat Reviewer" in notice
    ch = _read(r.path, "OEBPS/ch001.xhtml")
    assert 'class="arc-mark">Advance Reader Copy for Pat Reviewer \u2014 not for sale<' in ch
    assert ch.index("</h1>") < ch.index("arc-mark")
    normal = build_epub(book, tmp_path / "n.epub")
    uid = lambda p: _read(p, "OEBPS/content.opf").split('id="uid">')[1].split("<")[0]  # noqa: E731
    assert uid(r.path) != uid(normal.path)
    assert "arc.xhtml" not in zipfile.ZipFile(normal.path).namelist()
    assert not any(f.level == "error" for f in kdp.run_epubcheck(str(r.path)))


def test_arc_without_watermark_by_default(book, tmp_path):
    r = build_epub(book, tmp_path / "a.epub", arc=arc.settings(book))
    assert "arc-mark" not in _read(r.path, "OEBPS/ch001.xhtml")
    assert "Prepared for" not in _read(r.path, "OEBPS/arc.xhtml")


def test_cli_arc_many_reviewers_no_version_bump(proj, capsys):
    (proj / "book.yaml").write_text((proj / "book.yaml").read_text() + '\narc:\n  release_date: "June 2027"\n', encoding="utf-8")
    assert main(["build", str(proj), "--arc", "--reviewer", "Ana, Bo", "--watermark", "--no-check"]) == 0
    out = capsys.readouterr().out
    assert "_ARC_Ana.epub" in out and "_ARC_Bo.epub" in out and "not a versioned build" in out
    files = sorted(p.name for p in (proj / "output").glob("*_ARC_*.epub"))
    assert len(files) == 2
    assert "June 2027" in _read(next((proj / "output").glob("*_ARC_Ana.epub")), "OEBPS/arc.xhtml")
    assert not (proj / ".seriousbooks-state.json").exists() or "build" not in (proj / ".seriousbooks-state.json").read_text()
