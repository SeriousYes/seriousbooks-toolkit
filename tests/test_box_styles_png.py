"""Saved box styles (litrpg: styles:) and pictures (PNG) of boxes and story blocks."""
import io
import json
import re
import zipfile

import pytest
import yaml
from PIL import Image

from seriousbooks_toolkit import kdp, png, rrpreview, serial, statbox as sx, storyblocks as sb
from seriousbooks_toolkit.build import build_epub
from seriousbooks_toolkit.config import ConfigError, load_config
from seriousbooks_toolkit.convert import md_block

CHAPTER = """# Styles

```quest style=ember Relight the Lamp
Objective: Find the keeper
Reward: 50 XP
```

```system style=nope Careful
HP: 5
```

```sign style=ember Rules
KEEP OFF
```

```chat A and B
A: Hi
B: Hello
```

```letter
Dear X,

Hello.

-- Y
```
"""
STYLES = {"ember": {"frame": "double", "bg": "#6a2418"}, "sand": {"bg": "#e8d9b5", "frame": "plain"}}


def mkbook(folder, chapter=CHAPTER, styles=STYLES, **extra):
    (folder / "chapters").mkdir(parents=True)
    (folder / "chapters" / "01.md").write_text(chapter, encoding="utf-8")
    data = {"title": "Style Book", "author": "Ann Invented", "profile": False, "litrpg": {"styles": styles} if styles else {}, **extra}
    (folder / "book.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    return load_config(folder / "book.yaml", use_profile=False)


# ---- validation ------------------------------------------------------------------------------------------
def test_styles_are_checked_in_plain_words(tmp_path):
    book = mkbook(tmp_path / "ok")
    assert book.box_styles == {"ember": {"frame": "double", "bg": "#6a2418"}, "sand": {"bg": "#e8d9b5", "frame": "plain"}}
    for i, (bad, words) in enumerate((
        ({"box": {"bg": "#000000"}}, "built-in"),
        ({"Bad Name": {"bg": "#000000"}}, "must start with a letter"),
        ({"x": {"bg": "red"}}, "colour like #5a1f1f"),
        ({"x": {"frame": "fancy"}}, "frame must be one of"),
        ({"x": {"fg": "#ffffff"}}, "background colour"),
        ({"x": {"bg": "#777777", "fg": "#888888"}}, "hard to read"),
        ({"x": {"size": 3}}, "unknown setting"),
        ([1, 2], "must be a list of named looks"),
    )):
        with pytest.raises(ConfigError, match=words):
            mkbook(tmp_path / f"bad{i}", styles=bad)


def test_automatic_colours_are_always_readable():
    for bg in ("#000000", "#ffffff", "#808080", "#ff0000", "#00ff00", "#e8d9b5", "#6a2418", "#123456"):
        b, bar, fg = sx.style_colors("quest", sx.normalize_styles({"s": {"bg": bg}})["s"])
        assert rrpreview.contrast(rrpreview.parse_color(fg), rrpreview.parse_color(b)) >= 4.5, bg
        assert rrpreview.contrast(rrpreview.parse_color(fg), rrpreview.parse_color(bar)) >= 4.5, bg


# ---- the saved look is used ----------------------------------------------------------------------------------
def test_epub_frame_and_undefined_warning_and_epubcheck(tmp_path):
    book = mkbook(tmp_path / "b")
    r = build_epub(book, tmp_path / "o.epub")
    z = zipfile.ZipFile(r.path)
    css = z.read("OEBPS/style.css").decode()
    assert re.search(r"\.sbx\.sbx-s-ember \{[^}]*double", css) and re.search(r"\.sbx\.sbx-s-sand \{[^}]*border: 0", css)
    assert re.search(r"\.sbs-sign\.sbs-s-ember \{[^}]*double", css)
    ch = next(z.read(n).decode() for n in z.namelist() if re.match(r"OEBPS/ch\d+\.xhtml", n))
    assert "sbx-s-ember" in ch and "sbs-s-ember" in ch
    assert any("style=nope" in w and "default look" in w for w in r.warnings)
    assert not any("ember" in w for w in r.warnings)
    assert not re.search(r"\.sbx[^{]*\{[^}]*(?<![-\w])color:\s*#", css)
    if kdp.find_epubcheck() is not None:
        res = kdp.run_epubcheck(str(r.path))
        assert "0 fatals / 0 errors / 0 warnings" in res[0].msg, res[0].msg


def test_royal_road_uses_the_saved_colours_and_stays_clean(tmp_path):
    book = mkbook(tmp_path / "rr")
    ch = serial.load_chapters(book.chapters_dir, book.scene_break)[0]
    body = serial.render_chapter(book, ch, 1, "royalroad")["body"]
    assert "background-color:#6a2418" in body                      # the quest and the sign
    assert body.count("#6a2418") >= 3 and "#5a4217" not in body       # not the quest's built-in brown
    clean, flags = rrpreview.sanitize(body)
    assert flags == [], flags


def test_console_frame_in_a_saved_style_gives_monospace_on_royal_road(tmp_path):
    book = mkbook(tmp_path / "c", styles={"term": {"frame": "console", "bg": "#103010"}})
    ch = serial.load_chapters(book.chapters_dir, book.scene_break)[0]
    (book.base / "chapters" / "01.md").write_text("# T\n\n```system style=term\nHP: 1\n```\n", encoding="utf-8")
    ch = serial.load_chapters(book.chapters_dir, book.scene_break)[0]
    assert "<code>" in serial.render_chapter(book, ch, 1, "royalroad")["body"]


def test_print_pdf_accepts_saved_styles(tmp_path):
    from pypdf import PdfReader
    from seriousbooks_toolkit import print as pr
    import reportlab
    from pathlib import Path
    vera = Path(reportlab.__file__).parent / "fonts"          # the same fonts the other print tests use
    fonts = {k: str(vera / n) for k, n in (("regular", "Vera.ttf"), ("bold", "VeraBd.ttf"), ("italic", "VeraIt.ttf"), ("bolditalic", "VeraBI.ttf"))}
    book = mkbook(tmp_path / "p", print={"fonts": fonts})
    path = tmp_path / "p.pdf"
    pr.build_print_pdf(book, path)
    text = "".join(p.extract_text() for p in PdfReader(str(path)).pages)
    assert "Relight the Lamp" in text and "KEEP OFF" in text


def test_style_token_round_trip_and_builtin_still_work():
    b = sx.parse_box("quest", "style=Ember_2 Title", "A: b")
    assert b.style == "ember_2" and b.title == "Title"
    h = sx.to_epub_html(b)
    back = sx.from_epub_html(sx._DIV.search(h))
    assert back.style == "ember_2" and back.title == "Title"
    assert sx.undefined_styles(h + "sbs-s-double", {}) == ["ember_2"] and sx.undefined_styles(h, {"ember_2": {}}) == []


# ---- pictures -----------------------------------------------------------------------------------------------
def test_every_kind_renders_a_picture(tmp_path):
    book = mkbook(tmp_path / "png")
    blocks = png.chapter_blocks(book, 1)
    assert [b["label"] for b in blocks] == ["Quest", "System message", "Sign", "Text messages", "Letter"]
    assert blocks[0]["group"] == "LitRPG box" and blocks[2]["group"] == "Story block"
    files = png.export(book, 1, width=720, background="light", out_dir=tmp_path / "pics")
    assert len(files) == 5
    for f in files:
        im = Image.open(f)
        assert im.format == "PNG" and im.width == 720 and 80 < im.height < 3000
    one = png.export(book, 1, 2, out_dir=tmp_path / "one")
    assert len(one) == 1 and one[0].name.startswith("ch01-2-system-message")


def test_picture_uses_the_saved_colour_and_the_background_choice(tmp_path):
    book = mkbook(tmp_path / "col")
    box = png.blocks_in(serial.load_chapters(book.chapters_dir, book.scene_break)[0].body)[0]
    im = png.render(box, book.box_styles, 1080, "transparent")
    px = im.getpixel((im.width // 2, im.height // 2))
    assert im.getpixel((2, 2))[3] == 0                                   # transparent margin
    assert any(abs(a - b) < 40 for a, b in zip(px[:3], (0x6a, 0x24, 0x18))) or px[3] == 255
    colours = {c for _n, c in im.getcolors(maxcolors=200000)}
    assert (0x6a, 0x24, 0x18, 255) in colours
    dark = png.render(box, book.box_styles, 600, "dark")
    assert dark.getpixel((2, 2))[:3] == (16, 18, 22)
    with pytest.raises(ConfigError):
        png.render(box, None, 600, "pink")


def test_picture_text_is_escaped_and_long_text_wraps(tmp_path):
    long = "word " * 200
    book = mkbook(tmp_path / "l", f"# T\n\n```chat\nA: <b>x</b> & {long}\nB: ok\n```\n", styles=None)
    f = png.export(book, 1, out_dir=tmp_path / "pp", width=800)[0]
    im = Image.open(f)
    assert im.width == 800 and im.height > 600                        # wrapped onto many lines, not one huge line


def test_picture_errors_are_plain(tmp_path):
    book = mkbook(tmp_path / "e", "# T\n\nNo boxes.\n", styles=None)
    with pytest.raises(ConfigError, match="no LitRPG boxes or story blocks"):
        png.export(book, 1)
    book = mkbook(tmp_path / "e2")
    with pytest.raises(ConfigError, match="pick a number from 1 to 5"):
        png.export(book, 1, 9)
    with pytest.raises(ConfigError, match="out of range"):
        png.export(book, 4)


def test_cli_box_png(tmp_path, capsys):
    from seriousbooks_toolkit.cli import main
    book = mkbook(tmp_path / "cli")
    assert main(["box-png", str(book.base), "--list"]) == 0
    assert "1. Quest: Relight the Lamp" in capsys.readouterr().out
    assert main(["box-png", str(book.base), "--box", "1", "--width", "800", "--background", "transparent"]) == 0
    assert (book.base / "output" / "pictures").is_dir() and len(list((book.base / "output" / "pictures").glob("*.png"))) == 1


def test_gui_endpoints(tmp_path):
    from tests.test_modules import _gui
    book = mkbook(tmp_path / "g")
    httpd, base, token, call = _gui(book.base)
    try:
        q = "?path=" + str(book.base)
        bl = json.loads(call("/api/blocks" + q + "&chapter=1")[1])["blocks"]
        assert len(bl) == 5
        code, body = call("/api/box-png", {"path": str(book.base), "chapter": 1, "n": 1, "width": 720, "background": "light"})
        rel = json.loads(body)["files"][0]
        assert code == 200 and rel.startswith("output/pictures/ch01-1-quest")
        import urllib.request
        data = urllib.request.urlopen(f"{base}/file?path={book.base}&rel={rel}&inline=1&t={token}").read()
        assert Image.open(io.BytesIO(data)).width == 720
        assert call("/api/box-png", {"path": str(book.base), "chapter": 9})[0] == 400
        assert call("/api/box-png", {"path": str(book.base), "chapter": 1, "background": "pink"})[0] == 400
        # saved styles go through the normal settings save, and a bad one is refused with a clear message
        data = json.loads(call("/api/settings" + q)[1])
        data["litrpg"]["styles"]["moss"] = {"bg": "#2f4f2f"}
        assert call("/api/settings", {"path": str(book.base), "data": data})[0] == 200
        assert "moss" in (book.base / "book.yaml").read_text()
        data["litrpg"]["styles"]["bad"] = {"bg": "#777777", "fg": "#888888"}
        code, body = call("/api/settings", {"path": str(book.base), "data": data})
        assert code == 400 and "hard to read" in json.loads(body)["error"]
    finally:
        httpd.shutdown()


def test_gui_has_the_saved_styles_and_picture_controls():
    from importlib import resources
    js = resources.files("seriousbooks_toolkit").joinpath("gui.js").read_text(encoding="utf-8")
    assert "Saved box styles" in js and "Save as picture" in js and "/api/box-png" in js and "/api/blocks" in js
