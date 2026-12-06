"""Google Docs and Scrivener imports. Invented sample text only."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from seriousbooks_toolkit.cli import main
from seriousbooks_toolkit.config import ConfigError
from seriousbooks_toolkit.convert import load_chapter
from seriousbooks_toolkit.importers import detect, import_manuscript, read_chapters
from tests.test_modules import _gui

LONG = "The lighthouse keeper counted gulls each dawn and wrote their numbers in a salt-stained ledger. " * 3


def _rtf(text: str) -> str:
    body = text.replace("\n", "\\par\n")
    return "{\\rtf1\\ansi{\\fonttbl\\f0 Times;}\\f0 " + body + "}"


def make_scriv(root: Path) -> Path:
    """A tiny Scrivener 3 project: Draft > [Folder 'Arrival' > 2 scenes], [Text 'Departure'], [Text excluded]."""
    proj = root / "Gulls.scriv"
    items = {"A1": "Folder", "S1": "Text", "S2": "Text", "D1": "Text", "X1": "Text"}
    texts = {"S1": "The ferry docked at noon.\nRain came sideways.", "S2": "The keeper waved from the rocks.",
             "D1": "* * *\nShe left on the morning boat.", "X1": "Notes I should not compile."}
    for uid, t in texts.items():
        d = proj / "Files" / "Data" / uid
        d.mkdir(parents=True)
        (d / "content.rtf").write_text(_rtf(t), encoding="utf-8")
    scrivx = f"""<?xml version="1.0" encoding="UTF-8"?>
<ScrivenerProject><Binder>
 <BinderItem UUID="DR" Type="DraftFolder"><Title>Draft</Title><Children>
  <BinderItem UUID="A1" Type="Folder"><Title>Arrival</Title><Children>
    <BinderItem UUID="S1" Type="Text"><Title>Scene 1</Title></BinderItem>
    <BinderItem UUID="S2" Type="Text"><Title>Scene 2</Title></BinderItem>
  </Children></BinderItem>
  <BinderItem UUID="D1" Type="Text"><Title>Departure</Title></BinderItem>
  <BinderItem UUID="X1" Type="Text"><Title>Scratch</Title><MetaData><IncludeInCompile>No</IncludeInCompile></MetaData></BinderItem>
 </Children></BinderItem>
 <BinderItem UUID="RS" Type="ResearchFolder"><Title>Research</Title></BinderItem>
</Binder></ScrivenerProject>"""
    (proj / "Gulls.scrivx").write_text(scrivx, encoding="utf-8")
    assert items
    return proj


def test_scrivener_binder_order_and_compile_flag(tmp_path):
    proj = make_scriv(tmp_path)
    assert detect(proj) == "scrivener"
    kind, chs, notes = read_chapters(proj)
    assert [t for t, _ in chs] == ["Arrival", "Departure"]
    assert "ferry docked" in chs[0][1] and "* * *" in chs[0][1] and "keeper waved" in chs[0][1]
    assert chs[0][1].index("ferry") < chs[0][1].index("keeper")
    assert "Notes I should not compile" not in json.dumps(chs)
    assert any("Include in Compile" in n for n in notes)


def test_import_writes_chapter_files_and_never_touches_source(tmp_path):
    proj = make_scriv(tmp_path)
    before = sorted((p, p.read_bytes()) for p in proj.rglob("*") if p.is_file())
    r = import_manuscript(proj, tmp_path / "book" / "chapters")
    assert [f.name for f in r["files"]] == ["01-arrival.md", "02-departure.md"]
    assert load_chapter(r["files"][0]).title == "Arrival"
    assert sorted((p, p.read_bytes()) for p in proj.rglob("*") if p.is_file()) == before
    r2 = import_manuscript(proj, tmp_path / "book" / "chapters")            # never overwrites; numbering continues
    assert [f.name for f in r2["files"]] == ["03-arrival.md", "04-departure.md"]


def test_google_docs_docx_splits_at_heading1(tmp_path):
    import docx
    d = docx.Document()
    d.add_paragraph("The Gull Ledger")                       # short title-page text: skipped
    d.add_heading("Chapter One: Salt", level=1)
    p = d.add_paragraph("The keeper was ")
    p.add_run("very").italic = True
    p.add_run(" tired.")
    d.add_paragraph("***")
    d.add_heading("Chapter Two: Wind", level=1)
    d.add_paragraph(LONG)
    src = tmp_path / "Gulls.docx"
    d.save(src)
    kind, chs, notes = read_chapters(src)
    assert kind == "docx" and [t for t, _ in chs] == ["Chapter One: Salt", "Chapter Two: Wind"]
    assert "*very*" in chs[0][1] and "* * *" in chs[0][1]
    assert any("title page" in n for n in notes)


def test_google_docs_html_zip_and_markdown(tmp_path):
    html = ('<html><head><style>.c4{font-style:italic}</style></head><body>'
            '<h1>Low Tide</h1><p>The sand was <span class="c4">cold</span>.</p><p>* * *</p>'
            '<h1>High Tide</h1><p>Water rose to the steps.</p><ul><li>- not a list</li></ul></body></html>')
    z = tmp_path / "Gulls.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("Gulls.html", html)
        f.writestr("images/image1.png", b"x")
    kind, chs, notes = read_chapters(z)
    assert kind == "html" and [t for t, _ in chs] == ["Low Tide", "High Tide"]
    assert "*cold*" in chs[0][1] and "* * *" in chs[0][1]
    assert any("images" in n for n in notes)
    md = tmp_path / "Gulls.md"
    md.write_text("# One\n\nFirst line.\n\n# Two\n\nSecond line.\n", encoding="utf-8")
    assert [t for t, _ in read_chapters(md)[1]] == ["One", "Two"]
    assert len(read_chapters(md, split=False)[1]) == 1


def test_txt_and_rtf_split_at_chapter_lines(tmp_path):
    t = tmp_path / "draft.txt"
    t.write_text("Chapter 1\n\nFog.\n\nChapter 2\n\nSun.\n", encoding="utf-8")
    assert [x for x, _ in read_chapters(t)[1]] == ["Chapter 1", "Chapter 2"]
    r = tmp_path / "draft.rtf"
    r.write_text(_rtf("Prologue\nA bell.\nChapter 1\nA boat."), encoding="utf-8")
    assert [x for x, _ in read_chapters(r)[1]] == ["Prologue", "Chapter 1"]
    one = tmp_path / "notes.txt"
    one.write_text("Just a paragraph with no headings.", encoding="utf-8")
    kind, chs, notes = read_chapters(one)
    assert len(chs) == 1 and chs[0][0] == "Notes" and any("Heading 1" in n for n in notes)


def test_unknown_source_is_a_clear_error(tmp_path):
    bad = tmp_path / "x.pages"
    bad.write_text("x")
    with pytest.raises(ConfigError, match="Google Docs export"):
        detect(bad)
    (tmp_path / "plainfolder").mkdir()
    with pytest.raises(ConfigError, match="Scrivener"):
        detect(tmp_path / "plainfolder")


def test_cli_import_into_project_and_build(tmp_path, proj, capsys):
    import shutil
    for f in (proj / "chapters").iterdir():
        f.unlink()
    src = make_scriv(tmp_path)
    assert main(["import", str(src), str(proj)]) == 0
    out = capsys.readouterr().out
    assert "imported 2 chapter(s)" in out and "scrivener" in out
    assert main(["build", str(proj), "--no-version", "--no-snapshot", "--no-check"]) == 0
    shutil.rmtree(proj / "output", ignore_errors=True)


def test_gui_wizard_import_endpoint(tmp_path):
    src = make_scriv(tmp_path)
    httpd, base, token, call = _gui(tmp_path)
    try:
        code, raw = call("/api/wizard/import", {"source": str(src)})
        assert code == 200, raw
        data = json.loads(raw)
        assert data["kind"] == "scrivener" and [c["title"] for c in data["chapters"]] == ["Arrival", "Departure"]
        assert all(Path(c["path"]).is_file() for c in data["chapters"])
    finally:
        httpd.shutdown()
