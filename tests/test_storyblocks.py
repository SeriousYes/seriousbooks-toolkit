"""Story blocks: text messages, letters and notes, signs and inscriptions, in every output."""
import re
import zipfile

import docx
import yaml

from seriousbooks_toolkit import kdp, rrpreview, serial, storyblocks as sb
from seriousbooks_toolkit.build import build_epub
from seriousbooks_toolkit.config import load_config
from seriousbooks_toolkit.convert import load_chapter, md_block

CHAPTER = """# The Harbor

Before.

```chat Mira and Dray
Mira: Are you at the harbor?
Dray (9:41 pm): Always. Bring tea & a <lamp>.
[9:42 pm]
Mira: On my way.
bring the lamp
```

```letter Tuesday evening
Dear Hobb,

The lamp is out.

-- Wren
```

:::sign Keeper's Rules
NO LANTERNS PAST THE SECOND STEP
---
By order of the Harbor Board
:::

After.
"""


def mkbook(folder, chapter=CHAPTER, **cfg):
    (folder / "chapters").mkdir(parents=True)
    (folder / "chapters" / "01.md").write_text(chapter, encoding="utf-8")
    data = {"title": "Story Book", "author": "Ann Invented", "profile": False, **cfg}
    (folder / "book.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    return load_config(folder / "book.yaml", use_profile=False)


def test_chat_parse_senders_sides_times_and_notes():
    s = sb.parse_story("chat", "Mira and Dray", "Mira: Hi\nDray (9:41): Hello\n[later]\nMira: Wait\nmore from Mira\nWord salad here, not a sender: x")
    assert s.kind == "chat" and s.title == "Mira and Dray"
    msgs = [r for r in s.rows if r[0] == "msg"]
    assert [(m[1], m[4]) for m in msgs[:3]] == [("Mira", "left"), ("Dray", "right"), ("Mira", "left")]
    assert msgs[1][3] == "9:41" and msgs[3][1] == "Mira" and msgs[3][2] == "more from Mira"
    assert ("note", "later") in s.rows
    assert msgs[4][1] == "Mira"                                 # a long "sender" with punctuation is just more text


def test_me_puts_that_sender_on_the_right():
    s = sb.parse_story("sms", 'me=Mira "A chat"', "Mira: one\nDray: two")
    assert [(r[1], r[4]) for r in s.rows] == [("Mira", "right"), ("Dray", "left")]
    s = sb.parse_story("chat", 'me="Mira Vance"', "Mira Vance: one\nDray: two")
    assert s.me == "Mira Vance" and s.rows[0][4] == "right"


def test_letter_signature_and_date():
    s = sb.parse_story("letter", "Tuesday", "Dear Hobb,\n\nLine one\nline two.\n\n\u2014 Wren\n")
    assert s.rows == [("p", "Dear Hobb,"), ("p", "Line one line two."), ("signed", "Wren")] and s.title == "Tuesday"
    assert sb.parse_story("letter", "", "-- Only a line").rows == [("p", "-- Only a line")]
    assert sb.kind_of("note") == "letter" and sb.kind_of("inscription") == "sign" and sb.kind_of("system") is None


def test_sign_rows():
    s = sb.parse_story("sign", "style=plain Rules", "# Big\nONE\n---\ntwo")
    assert s.style == "plain" and s.rows == [("head", "Big"), ("line", "ONE"), ("rule",), ("line", "two")]


def test_markup_is_escaped_and_round_trips():
    for word, info, body in (("chat", "A & B", "A: <b>hi</b> & bye\nB (1:00): ok"), ("letter", "Dated <1>", "Dear <x>\n\n-- Me & you"),
                             ("sign", "style=double T&C", "A <b>\n---\nB")):
        s = sb.parse_story(word, info, body)
        h = sb.to_epub_html(s)
        assert "<b>" not in h and "<x>" not in h and "<1>" not in h                    # markup in a story is shown, never run
        back = sb.from_epub_html(sb._DIV.search(h))
        assert back.kind == s.kind and back.rows == s.rows and back.title == s.title and back.style == s.style, (word, back, s)
        assert sb.has_stories(h)


def test_md_txt_docx_markers(tmp_path):
    h = md_block(CHAPTER)
    assert h.count("sbs-bubble") == 4 and 'class="letter"' in h and "sbs-sign" in h and "```" not in h and ":::" not in h
    assert h.index("Before.") < h.index("sbs-chat") < h.index("letter") < h.index("sbs-sign") < h.index("After.")
    t = tmp_path / "c.txt"
    t.write_text("A Title\n\nHello.\n\n```chat\nA: one\n\nB: two after a blank line\n```\n\nBye.\n", encoding="utf-8")
    c = load_chapter(t)
    assert c.title == "A Title" and c.body.count("sbs-bubble") == 2
    d = docx.Document()
    d.add_heading("Doc", 1)
    d.add_paragraph("Before.")
    for line in ("```sign Warning", "KEEP OFF", "---", "Thank you", "```"):
        d.add_paragraph(line)
    d.add_paragraph("```note")
    d.add_paragraph("Dear X,")
    d.add_paragraph("```")
    d.add_paragraph("After.")
    f = tmp_path / "c.docx"
    d.save(f)
    c = load_chapter(f)
    assert "sbs-sign" in c.body and "KEEP OFF" in c.body and "sbs-rule" in c.body and "```" not in c.body and "sbs-note" in c.body
    assert c.body.index("Before.") < c.body.index("sbs-sign") < c.body.index("After.")


def test_plain_code_fences_and_litrpg_still_work():
    h = md_block("```python\nprint(1)\n```\n\n```system\nHP: 1\n```\n")
    assert "<code" in h and "sbx-system" in h and "sbs" not in h


def test_epub_markup_css_accessibility_and_epubcheck(tmp_path):
    book = mkbook(tmp_path / "b")
    r = build_epub(book, tmp_path / "o.epub")
    z = zipfile.ZipFile(r.path)
    ch = next(z.read(n).decode() for n in z.namelist() if re.match(r"OEBPS/ch\d+\.xhtml", n))
    assert 'aria-label="Text messages: Mira and Dray"' in ch and 'aria-label="Sign: Keeper' in ch and "&lt;lamp&gt;" in ch
    assert ">Mira:</span>" in ch                                 # the sender is text, not only a side
    css = z.read("OEBPS/style.css").decode()
    assert ".sbs-bubble" in css and ".sbs-sign" in css
    assert not re.search(r"\.sbs[^{]*\{[^}]*(?<![-\w])color:\s*#", css)       # outlines only: the reader's own text colour
    assert not re.search(r"\.sbs[^{]*\{[^}]*background", css)
    assert "contents" in z.read("OEBPS/content.opf").decode()
    if kdp.find_epubcheck() is not None:
        res = kdp.run_epubcheck(str(r.path))
        assert "0 fatals / 0 errors / 0 warnings" in res[0].msg, res[0].msg


def test_print_pdf(tmp_path):
    from pypdf import PdfReader
    from seriousbooks_toolkit import print as pr
    for style in ("double", "box", "plain", "console"):
        book = mkbook(tmp_path / style)
        sign = CHAPTER.replace("sign Keeper's Rules", f"sign style={style} Keeper's Rules")
        (book.base / "chapters" / "01.md").write_text(sign, encoding="utf-8")
        path = tmp_path / f"{style}.pdf"
        pr.build_print_pdf(book, path)
        text = "".join(p.extract_text() for p in PdfReader(str(path)).pages)
        assert "Mira:" in text and "Dray:" in text and "Dear Hobb" in text and "NO LANTERNS" in text and "```" not in text


def render(tmp_path, platform):
    book = mkbook(tmp_path / platform)
    ch = serial.load_chapters(book.chapters_dir, book.scene_break)[0]
    return serial.render_chapter(book, ch, 1, platform)


def test_royal_road_is_clean_tables_and_a_blockquote(tmp_path):
    body = render(tmp_path, "royalroad")["body"]
    assert "class=" not in body and "sbs" not in body and "<table" in body and "<blockquote>" in body
    assert "&lt;lamp&gt;" in body and "text-align:right" in body and "text-align:left" in body
    clean, flags = rrpreview.sanitize(body)
    assert flags == [], flags
    assert clean.count("<table") == 2


def test_story_colours_are_readable():
    for k, (bg, fg) in sb.RR.items():
        assert rrpreview.contrast(rrpreview.parse_color(bg), rrpreview.parse_color(fg)) >= 7, k


def test_other_sites_get_a_quote_and_text_sites_plain_lines(tmp_path):
    q = render(tmp_path, "ao3")["body"] if "ao3" in serial.PLATFORMS else render(tmp_path, "substack")["body"]
    assert "<blockquote>" in q and "<table" not in q and "<strong>Mira:</strong>" in q and "sbs" not in q
    for plat in ("scribblehub", "wattpad"):
        if plat in serial.PLATFORMS:
            t = render(tmp_path, plat)["body"]
            assert "Mira: Are you at the harbor?" in t and "Dray: Always" in t and "[ Mira and Dray ]" in t
            assert "    Dear Hobb," in t and "-- Wren" in t and "[ Keeper's Rules ]" in t and "sbs" not in t and "<" not in t.replace("<lamp>", "")


def test_paste_pack_preview_notes_zero(tmp_path):
    book = mkbook(tmp_path / "pp")
    pack = serial.paste_pack(book, "royalroad")
    assert pack["chapters"][0]["preview_notes"] == 0
    assert serial.rr_preview(book, 1)["flags"] == []


def test_editor_menu_has_story_blocks():
    from importlib import resources
    js = resources.files("seriousbooks_toolkit").joinpath("gui.js").read_text(encoding="utf-8")
    assert "```chat" in js and "```letter" in js and "```sign" in js and "Story blocks" in js
