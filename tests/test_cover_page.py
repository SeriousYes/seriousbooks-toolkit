"""Cover generation, wrap math, GUI endpoints and mocked Grok art (v0.4.0)."""
import base64
import io
import json
from pathlib import Path

import pytest
from PIL import Image

from seriousbooks_toolkit import cover
from seriousbooks_toolkit.cli import main
from seriousbooks_toolkit.config import ConfigError, load_config
from tests.test_modules import _gui


def test_template_presets_sizes_and_ratios(book, tmp_path):
    for name in ("minimal", "bold", "classic", "sci-fi"):
        r = cover.generate_covers(book, mode="template", preset=name, pages=120)
        opt = r["options"][0]
        ebook = Image.open(book.base / opt["ebook"]["rel"])
        assert ebook.size == (1600, 2560)
        assert ebook.size[1] / ebook.size[0] == pytest.approx(1.6)
        wrap = Image.open(book.base / opt["wrap"]["rel"])
        g = opt["wrap"]["guides"]
        assert wrap.size == (g["width_px"], g["height_px"])
        assert wrap.size[0] / wrap.size[1] == pytest.approx(g["width_in"] / g["height_in"], abs=1e-3)
        audio = Image.open(book.base / opt["audiobook"]["rel"])
        assert audio.size == (3000, 3000)
        assert cover.is_generated_cover(book.base / opt["ebook"]["rel"])


def test_wrap_guides_math_matches_wrap_size():
    g = cover.wrap_guides((6, 9), 300, "white")
    expected = cover.wrap_size((6, 9), 300, "white")
    assert g["width_in"] == pytest.approx(expected["width"])
    assert g["height_in"] == pytest.approx(expected["height"])
    assert g["spine_in"] == pytest.approx(expected["spine"])
    assert g["width_px"] == round(expected["width"] * 300)
    assert g["height_px"] == round(expected["height"] * 300)
    assert g["bleed_px"] == round(0.125 * 300)
    # panels: back trim + spine + front trim + two bleeds = full width
    assert abs((g["back_trim"]["w"] + g["spine"]["w"] + g["front_trim"]["w"] + 2 * g["bleed_px"]) - g["width_px"]) <= 2
    assert g["spine"]["x"] == g["back_trim"]["x"] + g["back_trim"]["w"]
    assert g["front_trim"]["x"] == g["spine"]["x"] + g["spine"]["w"]


def test_kdp_pill_plain_words(tmp_path):
    good = tmp_path / "good.jpg"
    cover.save_cover_image(Image.new("RGB", (1600, 2560), "navy"), good, dpi=72)
    pill = cover.kdp_pill(good, "ebook")
    assert pill["level"] == "ok"
    assert "1600x2560" in pill["reason"]
    small = tmp_path / "small.jpg"
    Image.new("RGB", (1200, 1800), "navy").save(small, "JPEG")
    bad = cover.kdp_pill(small, "ebook")
    assert bad["level"] == "warn"
    assert "1600x2560" in bad["reason"] and "1200x1800" in bad["reason"]


def test_use_cover_keeps_the_old_file(book):
    old = book.cover
    assert old and old.is_file()
    old_bytes = old.read_bytes()
    r = cover.generate_covers(book, mode="template", preset="classic", pages=80, use=True)
    used = Path(r["used"]["path"])
    assert used.is_file() and used.resolve() != old.resolve()
    assert old.is_file() and old.read_bytes() == old_bytes
    fresh = load_config(book.base / "book.yaml")
    assert fresh.cover.resolve() == used.resolve()


def test_cli_cover_generate_template(proj, capsys):
    assert main(["cover", "generate", str(proj), "--template", "bold", "--pages", "100"]) == 0
    out = capsys.readouterr().out
    assert "option 1:" in out and "-ebook.png" in out and "-wrap.png" in out
    generated = list((proj / "cover" / "generated").glob("*bold*ebook.png"))
    assert generated and Image.open(generated[0]).size == (1600, 2560)
    # existing cover command still works
    assert main(["cover", str(proj), "--kind", "ebook", "--theme", "ember"]) == 0


def test_grok_generate_arts_mocked(book, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "test-key")
    sent = {}
    frames = []
    for color in ("red", "blue", "green"):
        buf = io.BytesIO()
        Image.new("RGB", (80, 120), color).save(buf, "PNG")
        frames.append(base64.b64encode(buf.getvalue()).decode())

    class R:
        def __enter__(self):
            return self
        def __exit__(self, *a):
            pass
        def read(self, *a):
            return json.dumps({"data": [{"b64_json": b} for b in frames]}).encode()

    monkeypatch.setattr(cover, "_urlopen", lambda req, timeout=0: (sent.update(body=json.loads(req.data), url=req.full_url), R())[1])
    r = cover.generate_covers(book, mode="grok", preset="classic", count=3, pages=90, prompt="a foggy lighthouse, no text")
    assert sent["url"] == "https://api.x.ai/v1/images/generations"
    assert sent["body"]["model"] == "grok-imagine-image-2.0"
    assert sent["body"]["n"] == 3
    assert "no text" in sent["body"]["prompt"]
    assert len(r["options"]) == 3
    assert Image.open(book.base / r["options"][0]["ebook"]["rel"]).size == (1600, 2560)


def test_grok_generate_needs_key(book):
    with pytest.raises(ConfigError, match="XAI_API_KEY"):
        cover.generate_covers(book, mode="grok", count=2)
    with pytest.raises(ConfigError, match="XAI_API_KEY"):
        cover.generate_arts(book)


def test_gui_cover_endpoints_token_protected(proj, tmp_path, monkeypatch):
    httpd, base, token, call = _gui(proj)
    try:
        import urllib.request
        html = urllib.request.urlopen(base + "/").read().decode()
        assert ">Cover<" in html and "cover-generate" in html and "Template (free)" in html
        assert "Add your xAI API key to use this" in html or "has_key" in html or "console.x.ai" in html
        assert call("/api/cover?path=" + str(proj), tok="wrong")[0] == 403
        code, body = call("/api/cover?path=" + str(proj))
        assert code == 200
        st = json.loads(body)
        assert st["title"] and st["current"]["width"]
        assert "presets" in st and "classic" in st["presets"]
        assert st["has_key"] is False
        assert st["image_model"] == "grok-imagine-image-2.0"
        assert st["image_url"] == "https://api.x.ai/v1/images/generations"

        # Template generate through the token-protected endpoint
        code, body = call("/api/cover", {"path": str(proj), "action": "generate", "mode": "template",
                                         "template": "minimal", "pages": 110})
        assert code == 200
        r = json.loads(body)
        assert r["ok"] and r["options"] and Image.open(proj / r["options"][0]["ebook"]["rel"]).size == (1600, 2560)

        old = (proj / "cover" / "cover.jpg")
        old_exists = old.is_file()
        old_bytes = old.read_bytes() if old_exists else b""
        code, body = call("/api/cover", {"path": str(proj), "action": "use", "rel": r["options"][0]["ebook"]["rel"]})
        assert code == 200
        used = json.loads(body)
        assert used["ok"] and (proj / used["rel"]).is_file()
        if old_exists:
            assert old.is_file() and old.read_bytes() == old_bytes

        # Choose a cover image (copy into cover/)
        src = tmp_path / "picked.png"
        Image.new("RGB", (1600, 2560), "teal").save(src, "PNG")
        code, body = call("/api/cover", {"path": str(proj), "action": "choose", "file": str(src)})
        assert code == 200
        chosen = json.loads(body)
        assert chosen["ok"] and (proj / chosen["rel"]).is_file()

        # Rebuild wrap
        code, body = call("/api/cover", {"path": str(proj), "action": "rebuild", "pages": 220})
        assert code == 200
        rebuilt = json.loads(body)
        assert rebuilt["ok"] and rebuilt["pages"] == 220 and (proj / "cover" / "wrap.png").is_file()

        # Grok path is mocked; never hits the real API
        monkeypatch.setenv("XAI_API_KEY", "k")
        buf = io.BytesIO()
        Image.new("RGB", (64, 96), "purple").save(buf, "PNG")
        payload = json.dumps({"data": [{"b64_json": base64.b64encode(buf.getvalue()).decode()}] * 2}).encode()

        class R:
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def read(self, *a): return payload
        monkeypatch.setattr(cover, "_urlopen", lambda req, timeout=0: R())
        # New server would be needed to pick up env? has_xai_key is read per request from env, good.
        code, body = call("/api/cover", {"path": str(proj), "action": "generate", "mode": "grok",
                                         "template": "classic", "count": 2, "pages": 90})
        assert code == 200
        grok = json.loads(body)
        assert grok["ok"] and len(grok["options"]) == 2 and grok["ai_disclosure"] is True

        # Friendly no-key response (does not crash)
        monkeypatch.delenv("XAI_API_KEY", raising=False)
        code, body = call("/api/cover", {"path": str(proj), "action": "generate", "mode": "grok"})
        assert code == 200
        nk = json.loads(body)
        assert nk["ok"] is False and nk["need_key"] is True and "console.x.ai" in (nk.get("console") or nk.get("error") or "")
    finally:
        httpd.shutdown()


def test_gui_cover_generate_without_token(proj):
    httpd, base, token, call = _gui(proj)
    try:
        assert call("/api/cover", {"path": str(proj), "action": "generate", "mode": "template"}, tok="nope")[0] == 403
    finally:
        httpd.shutdown()
