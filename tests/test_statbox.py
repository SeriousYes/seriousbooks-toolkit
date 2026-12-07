"""LitRPG boxes: markup, EPUB/print output, Royal Road copy, the preview sanitizer and its GUI endpoint."""
import re
import zipfile

import docx
import pytest
import yaml

from seriousbooks_toolkit import kdp, rrpreview, serial, statbox
from seriousbooks_toolkit.build import build_epub
from seriousbooks_toolkit.config import ConfigError, load_config
from seriousbooks_toolkit.convert import load_chapter, md_block

CHAPTER = """# The Cellar

Before the box.

```quest Goblin Hunt
Objective: Clear the cellar
Reward: 50 XP
You have accepted the quest.
- Bring a torch
- Bring a friend
---
Time limit: 10:30
```

After the box.

```system
[Level Up!]
Strength: +1
```

* * *

End.
"""


def mkbook(folder, chapter=CHAPTER, **cfg):
    (folder / "chapters").mkdir(parents=True)
    (folder / "chapters" / "01.md").write_text(chapter, encoding="utf-8")
    data = {"title": "Box Book", "author": "Ann Invented", "profile": False, **cfg}
    (folder / "book.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    return load_config(folder / "book.yaml", use_profile=False)


# ---- markup -------------------------------------------------------------------------------------
def test_parse_title_rows_and_kinds():
    b = statbox.parse_box("quest", "", "Goblin Hunt\nReward: 50 XP\nGood luck out there.\n- one\n---\nTime: 10:30")
    assert b.title == "Goblin Hunt"
    assert ("kv", "Reward", "50 XP") in b.rows and ("msg", "Good luck out there.") in b.rows
    assert ("li", "one") in b.rows and ("rule",) in b.rows and ("kv", "Time", "10:30") in b.rows


def test_title_forms():
    assert statbox.parse_box("system", "Big Alert", "HP: 1").title == "Big Alert"       # after the fence word
    assert statbox.parse_box("system", "", "# Heading\nHP: 1").title == "Heading"        # markdown heading
    assert statbox.parse_box("system", "", "[Notice]\nHP: 1").title == "Notice"           # bracketed
    assert statbox.parse_box("system", "", "Status Window\nHP: 1").title == "Status Window"
    assert statbox.parse_box("system", "", "HP: 1\nMP: 2").title == ""                    # no title when row first
    assert statbox.parse_box("quest", "", "Objective: x").title == "Quest"                 # kind default
    assert statbox.parse_box("system", "", "You have died.").title == ""                   # one message line, no title


def test_aliases_and_style_token():
    assert statbox.kind_of("SYS") == "system" and statbox.kind_of("level-up") == "levelup" and statbox.kind_of("python") is None
    b = statbox.parse_box("item", "style=double Rusty Key", "Rarity: Common")
    assert b.style == "double" and b.title == "Rusty Key"
    b = statbox.parse_box("item", "style=nonsense Key", "A: b")
    assert b.style == "nonsense" and b.title == "Key"       # any name is read; an undefined one is flagged when the book is built


def test_key_value_rules():
    b = statbox.parse_box("system", "", "x\nTime: 10:30\nThis sentence has a colon. Really: yes\nAbout: me")
    assert ("kv", "Time", "10:30") in b.rows and ("kv", "About", "me") in b.rows
    assert any(r[0] == "msg" for r in b.rows)                                              # sentence key is a message


def test_markup_is_escaped():
    h = md_block("```system\nName: <script>alert(1)</script> & Co\n```")
    assert "<script>" not in h and "&lt;script&gt;" in h and "&amp; Co" in h


def test_colon_fence_and_plain_fence_unchanged():
    h = md_block("Hi\n\n:::skill Fireball\nRank: 1\n:::\n\n```python\nprint(1)\n```\n")
    assert "sbx-skill" in h and "<code" in h and "print(1)" in h


def test_scene_break_dashes_inside_a_box_stay_inside():
    h = md_block("A\n\n```system\nHP: 1\n---\nMP: 2\n```\n\n---\n\nB")
    assert h.count('class="sb"') == 1 and 'class="sbx-rule"' in h


def test_txt_and_docx_markers(tmp_path):
    t = tmp_path / "c.txt"
    t.write_text("A Title\n\nHello.\n\n:::quest Find It\nReward: gold\n\nNote after a blank line\n:::\n\nBye.\n", encoding="utf-8")
    c = load_chapter(t)
    assert c.title == "A Title" and "sbx-quest" in c.body and "Reward:" in c.body and "Note after a blank line" in c.body
    d = docx.Document()
    d.add_heading("Doc", 1)
    d.add_paragraph("Before.")
    for line in ("```system Alert", "HP: 5", "---", "Careful.", "```"):
        d.add_paragraph(line)
    d.add_paragraph("After.")
    f = tmp_path / "c.docx"
    d.save(f)
    c = load_chapter(f)
    assert "sbx-system" in c.body and "Alert" in c.body and "sbx-rule" in c.body and "```" not in c.body
    assert c.body.index("Before.") < c.body.index("sbx-system") < c.body.index("After.")


# ---- EPUB ------------------------------------------------------------------------------------------
def test_epub_box_markup_css_and_epubcheck(tmp_path):
    book = mkbook(tmp_path / "b", litrpg={"box_style": "double"})
    r = build_epub(book, tmp_path / "o.epub")
    z = zipfile.ZipFile(r.path)
    ch = next(z.read(n).decode() for n in z.namelist() if re.match(r"OEBPS/ch\d+\.xhtml", n))
    assert 'role="group"' in ch and 'aria-label="Quest: Goblin Hunt"' in ch and "sbx-title" in ch
    css = z.read("OEBPS/style.css").decode()
    assert re.search(r"\.sbx \{[^}]*double", css) and "currentColor" in css
    assert not re.search(r"\.sbx[^{]*\{[^}]*(?<!-)color:\s*#", css)           # frame only: no forced text colour
    nav = z.read("OEBPS/contents.xhtml").decode()
    assert "Contents" in nav and 'idref="contents"' in z.read("OEBPS/content.opf").decode()
    if kdp.find_epubcheck() is not None:
        res = kdp.run_epubcheck(str(r.path))
        assert "0 fatals / 0 errors / 0 warnings" in res[0].msg, res[0].msg


def test_every_style_builds_and_epubcheck(tmp_path):
    for s in statbox.STYLES:
        chap = CHAPTER + f"\n```item style={s} Odd Coin\nRarity: Common\n```\n"
        book = mkbook(tmp_path / s, chap, litrpg={"box_style": s})
        r = build_epub(book, tmp_path / f"{s}.epub")
        css = zipfile.ZipFile(r.path).read("OEBPS/style.css").decode()
        assert f".sbx.sbx-s-{s}" in css
        if kdp.find_epubcheck() is not None:
            assert "0 fatals / 0 errors / 0 warnings" in kdp.run_epubcheck(str(r.path))[0].msg


def test_bad_box_style_is_a_clear_error(tmp_path):
    with pytest.raises(ConfigError, match="litrpg.box_style"):
        mkbook(tmp_path / "x", litrpg={"box_style": "glitter"})
    with pytest.raises(ConfigError, match="royalroad_width"):
        mkbook(tmp_path / "y", litrpg={"royalroad_width": 5})


def test_print_pdf_draws_boxes(tmp_path):
    from seriousbooks_toolkit import print as pr
    from pypdf import PdfReader
    for style in ("box", "double", "console", "plain"):
        book = mkbook(tmp_path / style, CHAPTER, litrpg={"box_style": style})
        path = tmp_path / f"{style}.pdf"
        pr.build_print_pdf(book, path)
        text = "".join(p.extract_text() for p in PdfReader(str(path)).pages)
        assert "Goblin Hunt" in text and "50 XP" in text and "```" not in text


# ---- Royal Road / other sites --------------------------------------------------------------------------
def rr(tmp_path, **cfg):
    book = mkbook(tmp_path / "rr", **cfg)
    chs = serial.load_chapters(book.chapters_dir, book.scene_break)
    return book, chs[0]


def test_royalroad_body_is_a_table_that_survives_the_cleaner(tmp_path):
    book, ch = rr(tmp_path)
    body = serial.render_chapter(book, ch, 1, "royalroad")["body"]
    assert "<table" in body and "class=" not in body and "sbx" not in body
    assert "background-color:" in body and "color:" in body
    clean, flags = rrpreview.sanitize(body)
    assert clean.count("<table") == 2 and "background-color" in clean
    assert flags == [], flags                                   # nothing we generate is removed or flagged


def test_every_box_colour_pair_is_readable():
    for kind, k in statbox.KINDS.items():
        for bg in (k["bg"], k["bar"]):
            ratio = rrpreview.contrast(rrpreview.parse_color(k["fg"]), rrpreview.parse_color(bg))
            assert ratio >= 7, (kind, bg, ratio)
        assert rrpreview.parse_color(k["fg"]) not in ((255, 255, 255), (0, 0, 0))   # pure white/black get swapped by RR


def test_royalroad_width_setting(tmp_path):
    book, ch = rr(tmp_path, litrpg={"royalroad_width": 60})
    assert 'style="width:60%"' in serial.render_chapter(book, ch, 1, "royalroad")["body"]


def test_other_html_sites_get_a_block_quote_and_text_sites_plain_lines(tmp_path):
    book, ch = rr(tmp_path)
    ao3 = serial.render_chapter(book, ch, 1, "ao3")["body"]
    assert "<blockquote>" in ao3 and "<table" not in ao3 and "<strong>Reward:</strong> 50 XP" in ao3
    sh = serial.render_chapter(book, ch, 1, "scribblehub")["body"]
    assert "[ Goblin Hunt ]\nObjective: Clear the cellar\nReward: 50 XP" in sh and "<" not in sh
    assert "- Bring a torch" in sh and "Before the box." in sh
    md = serial.render_chapter(book, ch, 1, "royalroad", "md")["body"]
    assert "[ Goblin Hunt ]" in md


def test_paste_pack_plain_fallback_has_lines_not_run_together_cells(tmp_path):
    book, ch = rr(tmp_path)
    r = serial.render_chapter(book, ch, 1, "royalroad")
    assert "Reward: 50 XP" in r["plain"] and "<" not in r["plain"]
    pack = serial.paste_pack(book, "royalroad")
    assert pack["chapters"][0]["preview_notes"] == 0


# ---- sanitizer ----------------------------------------------------------------------------------------
def levels(flags):
    return {f["level"] for f in flags}


def test_sanitizer_strips_and_flags():
    src = ('<p class="x" id="y" style="color:#334455;border:1px solid red;box-shadow:0 0 3px #000;text-align:center">Hi</p>'
           '<script>alert(1)</script><style>p{color:red}</style><marquee>wheee</marquee>'
           '<table border="1" style="width:80%"><tr><td class="c" style="background-color:#111111;color:#222222">Dim</td></tr></table>'
           '<a href="javascript:evil()" onclick="x()">link</a>')
    clean, flags = rrpreview.sanitize(src)
    assert "script" not in clean and "alert" not in clean and "<style" not in clean and "marquee" not in clean
    assert "wheee" in clean                                       # unknown tags keep their text
    assert "class=" not in clean and "id=" not in clean and "onclick" not in clean and "javascript:" not in clean
    assert "border:" not in clean and "box-shadow" not in clean
    assert "color:#334455" in clean and "text-align:center" in clean
    text = " ".join(f["text"] for f in flags)
    assert "class" in text and "Border CSS" in text and "box-shadow" in text and "<script>" in text and "padding" not in text.split("removed")[0]
    assert "hard to read" in text                                 # #222 on #111
    assert "removed" in levels(flags) and "warn" in levels(flags) and "changed" in levels(flags)


def test_sanitizer_flags_pure_white_and_missing_background_and_wide_tables():
    _, f1 = rrpreview.sanitize('<p style="color:#ffffff">x</p>')
    assert any("Pure white" in f["text"] for f in f1)
    _, f2 = rrpreview.sanitize('<span style="color:#101010">x</span>')
    assert any("no background" in f["text"] for f in f2)
    _, f3 = rrpreview.sanitize('<table style="width:900px"><tr><td>x</td></tr></table>')
    assert any("phone" in f["text"] for f in f3)
    clean, f4 = rrpreview.sanitize("<p>Plain <em>text</em> &amp; more</p><hr><br>")
    assert f4 == [] and "&amp;" in clean and "<hr>" in clean


def test_preview_documents_swap_pure_colours_and_use_theme(tmp_path):
    clean, _ = rrpreview.sanitize('<p style="color:#ffffff">white</p><p style="color:#000000">black</p>')
    light = rrpreview.preview_document(clean, "T", "light")
    dark = rrpreview.preview_document(clean, "T", "dark")
    assert "color:#ffffff" not in light and "color:#000000" in light
    assert "color:#000000" not in dark and "color:#ffffff" in dark
    assert "background:#ffffff" in light.replace(" ", "") or "#ffffff" in light
    assert "#1e1e1e" in dark and "viewport" in dark


def test_rr_preview_api_shape_and_gui_endpoint(tmp_path):
    book, _ = rr(tmp_path)
    r = serial.rr_preview(book, 1)
    assert r["flags"] == [] and "<table" in r["html"] and "Goblin Hunt" in r["light"] and "Goblin Hunt" in r["dark"]
    with pytest.raises(ConfigError):
        serial.rr_preview(book, 9)
    # Scribble Hub is text, so its "preview" is the plain page
    from seriousbooks_toolkit import gui
    assert hasattr(gui, "schema") and "box_styles" in gui.schema()
