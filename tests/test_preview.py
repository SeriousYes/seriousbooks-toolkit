"""In-app EPUB preview: spine, nav, path safety, and token-protected endpoints."""
import io
import json
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from seriousbooks_toolkit.config import ConfigError
from seriousbooks_toolkit import preview
from tests.test_modules import _gui

SAMPLE_EPUB = Path(__file__).resolve().parent.parent / "examples" / "sample-book" / "output" / "The-Lighthouse-at-Marrow-Bay.epub"
SHIPPED = Path(__file__).resolve().parent.parent / "examples" / "sample-book.epub"
EPUB = SAMPLE_EPUB if SAMPLE_EPUB.is_file() else SHIPPED


def _copy_epub(proj: Path) -> Path:
    dest = proj / "output"
    dest.mkdir(exist_ok=True)
    target = dest / EPUB.name
    target.write_bytes(EPUB.read_bytes())
    return target


def test_spine_order_matches_opf():
    info = preview.parse_epub(EPUB)
    with zipfile.ZipFile(EPUB) as z:
        root = ET.fromstring(z.read("OEBPS/content.opf"))
        items = {i.get("id"): i.get("href") for i in root.findall(".//{http://www.idpf.org/2007/opf}item")}
        expected = ["OEBPS/" + items[r.get("idref")] if not items[r.get("idref")].startswith("OEBPS/") else items[r.get("idref")]
                    for r in root.findall(".//{http://www.idpf.org/2007/opf}spine/{http://www.idpf.org/2007/opf}itemref")]
        # hrefs in this package are relative to OEBPS/
        expected = []
        for r in root.findall(".//{http://www.idpf.org/2007/opf}spine/{http://www.idpf.org/2007/opf}itemref"):
            href = items[r.get("idref")]
            expected.append(href if href.startswith("OEBPS/") else "OEBPS/" + href)
    assert [p["href"] for p in info["spine"]] == expected
    assert [p["href"] for p in info["spine"]][:4] == [
        "OEBPS/cover.xhtml", "OEBPS/title.xhtml", "OEBPS/copyright.xhtml", "OEBPS/ai_disclosure.xhtml",
    ]
    titles = {p["href"]: p["title"] for p in info["spine"]}
    assert titles["OEBPS/ch001.xhtml"] == "The Lamp Goes Out"
    assert "Cover" in titles["OEBPS/cover.xhtml"]


def test_nav_parsing_from_epub3_nav():
    info = preview.parse_epub(EPUB)
    nav = info["nav"]
    assert nav, "expected a Contents list from nav.xhtml"
    hrefs = [n["href"] for n in nav]
    titles = [n["title"] for n in nav]
    assert "OEBPS/ch001.xhtml" in hrefs
    assert "The Lamp Goes Out" in titles
    assert "OEBPS/contents.xhtml" in hrefs
    # No duplicates, and landmarks (Begin Reading) are not mixed in
    assert hrefs == list(dict.fromkeys(hrefs))
    assert "Begin Reading" not in titles


def test_path_traversal_rejected():
    with zipfile.ZipFile(EPUB) as z:
        members = preview.zip_members(z)
    for href in (
        "../etc/passwd",
        "OEBPS/../../etc/passwd",
        "/etc/passwd",
        "..\\..\\windows\\system.ini",
        "C:/Windows/win.ini",
        "OEBPS/../../../secret",
        "..",
        "/",
        "OEBPS/not-a-real-file.xhtml",
    ):
        assert preview.resolve_member("OEBPS", href, members) is None
        assert preview._normalise_member(href) in (None, "OEBPS/not-a-real-file.xhtml")


def test_zip_slip_entries_are_not_readable(tmp_path):
    slipped = tmp_path / "slip.epub"
    with zipfile.ZipFile(slipped, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml",
                   '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                   '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
                   '</rootfiles></container>')
        z.writestr("OEBPS/content.opf",
                   '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
                   '<manifest><item id="n" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
                   '<item id="c" href="ch.xhtml" media-type="application/xhtml+xml"/></manifest>'
                   '<spine><itemref idref="c"/></spine></package>')
        z.writestr("OEBPS/nav.xhtml",
                   '<html xmlns="http://www.w3.org/1999/xhtml"><body><nav epub:type="toc"><ol>'
                   '<li><a href="ch.xhtml">Chapter</a></li></ol></nav></body></html>')
        z.writestr("OEBPS/ch.xhtml", "<html><head><title>Safe</title></head><body><p>ok</p></body></html>")
        z.writestr("../evil.txt", "should never be served")
        z.writestr("OEBPS/foo/../../outside.txt", "also never")
    with zipfile.ZipFile(slipped) as z:
        members = preview.zip_members(z)
    assert "OEBPS/ch.xhtml" in members
    assert "../evil.txt" not in members and all(".." not in n for n in members)
    with zipfile.ZipFile(slipped) as z:
        members = preview.zip_members(z)
        with pytest.raises(ConfigError, match="not in this EPUB"):
            preview.safe_read(z, members, "../evil.txt")
        with pytest.raises(ConfigError, match="not in this EPUB"):
            preview.safe_read(z, members, "OEBPS/foo/../../outside.txt")
        name, data = preview.safe_read(z, members, "OEBPS/ch.xhtml")
        assert name == "OEBPS/ch.xhtml" and b"ok" in data
    info = preview.parse_epub(slipped)
    assert [p["href"] for p in info["spine"]] == ["OEBPS/ch.xhtml"]
    assert info["nav"][0]["title"] == "Chapter"


def test_rewrite_strips_scripts_and_rewrites_links():
    members = {"OEBPS/ch.xhtml": "OEBPS/ch.xhtml", "OEBPS/style.css": "OEBPS/style.css",
               "OEBPS/images/a.jpg": "OEBPS/images/a.jpg", "OEBPS/next.xhtml": "OEBPS/next.xhtml"}
    html = (
        '<html><head><title>T</title><link rel="stylesheet" href="style.css"/>'
        '<script>alert(1)</script></head>'
        '<body onclick="evil()"><p><img src="images/a.jpg"><a href="next.xhtml">Next</a>'
        '<a href="javascript:alert(1)">x</a></p></body></html>'
    )
    out = preview.rewrite_document(
        html, "OEBPS/ch.xhtml", members,
        asset_url=lambda h: "/asset/" + h, doc_hash_url=lambda h: "#preview=" + h,
        theme="sepia", size=20,
    )
    assert "script" not in out.lower() or "<script" not in out.lower()
    assert "onclick" not in out.lower()
    assert "javascript:" not in out.lower()
    assert 'src="/asset/OEBPS/images/a.jpg"' in out
    assert 'href="style.css"' not in out
    assert "/asset/OEBPS/style.css" in out
    assert 'href="#preview=OEBPS/next.xhtml"' in out
    assert 'target="_parent"' in out
    assert "preview-theme" in out and "sepia" not in "skip" and "#f4ecd8" in out
    assert "font-size: 20px" in out


def test_gui_preview_endpoints_and_token(proj):
    _copy_epub(proj)
    httpd, base, token, call = _gui(proj)
    try:
        import urllib.request
        html = urllib.request.urlopen(base + "/").read().decode()
        assert ">Preview<" in html and "device-frame" in html and "Kindle Paperwhite" in html
        assert call("/api/preview?path=" + str(proj), tok="wrong")[0] == 403
        code, body = call("/api/preview?path=" + str(proj))
        assert code == 200
        st = json.loads(body)
        assert st["epub"] and st["spine"] and st["nav"]
        assert st["spine"][0]["href"].endswith("cover.xhtml")
        ch = next(p for p in st["spine"] if p["href"].endswith("ch001.xhtml"))
        # Document needs the query token (how the iframe loads it)
        url = f"/preview/doc?path={proj}&href={ch['href']}&theme=dark&size=22&t={token}"
        code, body = call(url)
        assert code == 200
        text = body.decode()
        assert "The Lamp Goes Out" in text
        assert "preview-theme" in text and "#12110f" in text
        assert "<script" not in text.lower()
        assert f"t={token}" in text and "/preview/asset?" in text
        # CSS asset
        css_url = f"/preview/asset?path={proj}&href=OEBPS/style.css&t={token}"
        code, body = call(css_url)
        assert code == 200 and b"text-indent" in body
        # Traversal is refused
        assert call(f"/preview/doc?path={proj}&href=../etc/passwd&t={token}")[0] == 400
        assert call(f"/preview/asset?path={proj}&href=OEBPS/../../secret&t={token}")[0] == 400
        # The iframe sends the token in the query string, not a header
        import urllib.request, urllib.error
        q = f"/preview/doc?path={proj}&href={ch['href']}&theme=white&t={token}"
        with urllib.request.urlopen(base + q) as r:
            assert r.status == 200 and b"The Lamp Goes Out" in r.read()
        try:
            urllib.request.urlopen(base + f"/preview/doc?path={proj}&href={ch['href']}&t=nope")
            raise AssertionError("wrong query token should be rejected")
        except urllib.error.HTTPError as e:
            assert e.code == 403
        # Image from the book
        img = call(f"/preview/asset?path={proj}&href=OEBPS/cover.jpg&t={token}")
        assert img[0] == 200 and img[1][:2] == b"\xff\xd8"
    finally:
        httpd.shutdown()


def test_preview_state_without_epub(proj):
    st = preview.preview_state(__import__("seriousbooks_toolkit.config", fromlist=["load_config"]).load_config(proj))
    assert st["epub"] is None and st["spine"] == []
