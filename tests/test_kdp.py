import io
import zipfile

from PIL import Image

from conftest import rewrite
from seriousbooks_toolkit import kdp
from seriousbooks_toolkit.build import build_epub


def jpeg(size, mode="RGB"):
    b = io.BytesIO()
    Image.new(mode, size, "white" if mode != "CMYK" else (0, 0, 0, 0)).save(b, "JPEG")
    return b.getvalue()


def levels(findings):
    return [(f.level, f.msg) for f in findings]


def test_cover_ideal_has_no_findings():
    assert kdp.check_cover(jpeg((1600, 2560)), 1000) == []


def test_cover_too_small_and_bad_ratio():
    f = kdp.check_cover(jpeg((500, 700)), 1000)
    assert any(x.level == "error" and "minimum" in x.msg for x in f)
    assert any(x.level == "warn" and x.fix == "cover-ratio" and "shorter than KDP" in x.msg for x in f)


def test_cover_cmyk_gray_png():
    assert any("CMYK" in x.msg and x.level == "error" for x in kdp.check_cover(jpeg((1600, 2560), "CMYK"), 1))
    assert any("grayscale" in x.msg for x in kdp.check_cover(jpeg((1600, 2560), "L"), 1))
    b = io.BytesIO()
    Image.new("RGB", (1600, 2560)).save(b, "PNG")
    assert any("PNG" in x.msg for x in kdp.check_cover(b.getvalue(), 1))


def test_cover_too_large():
    assert any("10,000" in x.msg for x in kdp.check_cover(jpeg((10100, 10100)) if False else _fake_big(), 1))


def _fake_big():
    # tiny header-only JPEG claiming 12000 x 20000 px is enough for the header parser
    import struct
    return b"\xff\xd8" + b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, 20000, 12000, 3) + b"\x00" * 20


def _mutate(epub, tmp_path, fn, name):
    out = tmp_path / "m.epub"
    zin = zipfile.ZipFile(epub)
    with zipfile.ZipFile(out, "w") as zout:
        for i in zin.infolist():
            data = zin.read(i.filename)
            if i.filename == name:
                data = fn(data.decode()).encode()
            zout.writestr(i, data, compress_type=i.compress_type)
    return str(out)


def test_detects_scripts_stores_forms_and_broken_links(book, tmp_path):
    r = build_epub(book, tmp_path / "b.epub")
    bad = _mutate(r.path, tmp_path, lambda s: s.replace("</body>",
        '<script>x()</script><a href="https://www.barnesandnoble.com/x">B&amp;N</a>'
        '<a href="https://example.com/newsletter/subscribe">join</a><a href="nope.xhtml">x</a></body>'), "OEBPS/about_author.xhtml")
    f = levels(kdp.check_epub(bad))
    assert any(l == "error" and "scripts" in m for l, m in f)
    assert any(l == "error" and "another eBook store" in m for l, m in f)
    assert any(l == "warn" and "sign-up form" in m for l, m in f)
    assert any(l == "error" and "broken internal link" in m for l, m in f)


def test_flags_missing_toc_and_bad_language(book, tmp_path):
    r = build_epub(book, tmp_path / "b.epub")
    bad = _mutate(r.path, tmp_path, lambda s: s.replace("<title>Contents</title>", "<title>Hello</title>"), "OEBPS/contents.xhtml")
    assert any("Contents page" in f.msg for f in kdp.check_epub(bad))
    bad2 = _mutate(r.path, tmp_path, lambda s: s.replace("<dc:language>en</dc:language>", "<dc:language>english!</dc:language>"), "OEBPS/content.opf")
    assert any(f.level == "error" and "language" in f.msg for f in kdp.check_epub(bad2))


def test_css_body_overrides_flagged(book, tmp_path):
    r = build_epub(book, tmp_path / "b.epub")
    bad = _mutate(r.path, tmp_path, lambda s: s + "\nbody { font-size: 14px; color: #123; }\n", "OEBPS/style.css")
    msgs = [f.msg for f in kdp.check_epub(bad)]
    assert any("font-size" in m for m in msgs) and any("color" in m for m in msgs)


def test_png_cover_converted_to_rgb_jpeg(proj, tmp_path):
    Image.new("RGBA", (1600, 2560), (10, 20, 30, 255)).save(proj / "cover" / "cover.png")
    b = rewrite(proj, lambda t: t.replace("cover/cover.jpg", "cover/cover.png"))
    r = build_epub(b, tmp_path / "b.epub")
    z = zipfile.ZipFile(r.path)
    assert "OEBPS/cover.jpg" in z.namelist()
    info = kdp.image_info(z.read("OEBPS/cover.jpg"))
    assert info["fmt"] == "jpeg" and info["mode"] == "rgb"


def test_large_inline_image_is_shrunk(proj, tmp_path):
    Image.new("RGB", (6000, 4000), "gray").save(proj / "images" / "big.png")
    (proj / "chapters" / "01_the_lamp_goes_out.md").write_text("# Big\n\nText.\n\n![](../images/big.png)\n")
    b = rewrite(proj, lambda t: t + "\nimage_alts: {big.png: A big grey picture}\n")
    z = zipfile.ZipFile(build_epub(b, tmp_path / "b.epub").path)
    img = [n for n in z.namelist() if n.startswith("OEBPS/images/") and n.endswith(".jpg")]
    sizes = [kdp.image_info(z.read(n)) for n in img]
    assert any(s["w"] <= 1600 for s in sizes) and not any(s["w"] > 1600 for s in sizes)
    assert 'alt="A big grey picture"' in z.read("OEBPS/ch001.xhtml").decode()
