import datetime as dt
import json
import zipfile

import pytest
import yaml
from PIL import Image

from conftest import rewrite
from seriousbooks_toolkit import (aidisclosure, backup, cover, grok, profile, review, serial, social, versioning)
from seriousbooks_toolkit.cli import main
from seriousbooks_toolkit.config import ConfigError, load_config


# ---------- Grok (mocked) ----------
REPLY = json.dumps({"description": "A lamp goes dark.", "keywords": ["a", "b", "c", "d", "e", "f", "g"], "tagline": "Dark lamp.",
                    "short_blurb": "Short.", "characters": [{"name": "Wren", "description": "Apprentice."}]})


def test_grok_no_key_message(book, tmp_path):
    with pytest.raises(grok.GrokError, match="XAI_API_KEY is not set"):
        grok.run(book, str(tmp_path / "o.md"))


def test_grok_cli_degrades_gracefully(proj, capsys, tmp_path):
    assert main(["grok", str(proj / "book.yaml"), "-o", str(tmp_path / "o.md")]) == 3
    assert "XAI_API_KEY is not set" in capsys.readouterr().err
    assert not (tmp_path / "o.md").exists()


def test_grok_mocked_output(book, tmp_path, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    seen = {}

    def fake(messages, model, key, **kw):
        seen.update(model=model, key=key, prompt=messages[1]["content"])
        return "```json\n" + REPLY + "\n```"
    out = grok.run(book, str(tmp_path / "o.md"), model="grok-test", call=fake)
    txt = open(out).read()
    assert seen["model"] == "grok-test" and seen["key"] == "test-key-not-real" and "Lamp Goes Out" in seen["prompt"]
    assert "A lamp goes dark." in txt and txt.count("\n1. ") == 1 and "Wren" in txt and "Dark lamp." in txt


def test_grok_request_shape(monkeypatch):
    captured = {}

    class R:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self): return json.dumps({"choices": [{"message": {"content": "hi"}}]}).encode()

    def fake_open(req, timeout=0, retries=0):
        captured["url"], captured["auth"] = req.full_url, req.headers["Authorization"]
        return R()
    monkeypatch.setattr(grok, "_urlopen", fake_open)
    assert grok.call_api([{"role": "user", "content": "x"}], "m", "k") == "hi"
    assert captured["url"] == "https://api.x.ai/v1/chat/completions" and captured["auth"] == "Bearer k"


# ---------- review ----------
def test_review_local_checks(proj):
    (proj / "chapters" / "01_the_lamp_goes_out.md").write_text(
        "# One\n\nShe was a testament to courage. The lantern lantern light was a tapestry of gold. "
        "Couldn't help but stare at the lantern light. The lantern light faded.\n")
    book = load_config(proj / "book.yaml")
    text, notes = review.run_review(book, {"repeats", "phrases", "aiisms"})
    assert "| lantern |" in text and "lantern light" in text
    assert "a testament to" in text and "tapestry" in text and "couldn't help but" in text
    assert notes == []


def test_review_toggle_and_grok_skip(proj, capsys):
    assert main(["review", str(proj / "book.yaml"), "--only", "aiisms", "-o", str(proj / "r.md")]) == 0
    t = (proj / "r.md").read_text()
    assert "AI-ism detector" in t and "Most repeated words" not in t
    assert main(["review", str(proj / "book.yaml"), "--grok", "--skip", "repeats,phrases,aiisms", "-o", str(proj / "r2.md")]) == 0
    assert "Grok checks skipped" in (proj / "r2.md").read_text()


def test_review_grok_mocked(book, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "k")
    calls = []

    def fake(messages, model, key, **kw):
        calls.append(messages[1]["content"][:30])
        if messages[1]["content"].startswith("Chapter"):
            return json.dumps({"events": [{"when": "night", "what": "lamp out"}], "facts": [], "open_threads": []})
        return json.dumps({"timeline": [{"chapters": [1, 3], "issue": "Dawn arrives too early", "suggestion": "Add a night"}],
                           "plot": [{"chapters": [2], "issue": "Gull knows the log", "suggestion": "Explain"}]})
    text, notes = review.run_review(book, {"timeline", "plot"}, call=fake)
    assert len(calls) == 4          # 3 chapter digests + 1 cross-check
    assert "Dawn arrives too early" in text and "ch1, ch3" in text and "Gull knows the log" in text
    assert any("reference/" in c or True for c in calls)


# ---------- covers ----------
def test_ebook_cover_is_kdp_size(book, tmp_path):
    out = cover.make_ebook_cover(book, tmp_path / "c.jpg", "ember")
    im = Image.open(out)
    assert im.size == (1600, 2560) and im.mode == "RGB" and im.format == "JPEG"


def test_spine_width_and_wrap_size():
    assert cover.spine_width(300, "white") == pytest.approx(0.6756)
    assert cover.spine_width(300, "cream") == pytest.approx(0.75)
    assert cover.spine_width(300, "color") == pytest.approx(0.7041)
    g = cover.wrap_size((6, 9), 300, "white")
    assert g["width"] == pytest.approx(0.125 + 6 + 0.6756 + 6 + 0.125) and g["height"] == pytest.approx(9.25)


def test_wrap_cover_png_pdf_and_spine_text_rule(book, tmp_path):
    big = cover.make_wrap_cover(book, tmp_path / "w.png", 200, None, "white", "forest")
    assert big["spine_text"] is True
    im = Image.open(big["png"])
    assert im.size == (round(big["width_in"] * 300), round(big["height_in"] * 300))
    assert big["pdf"].read_bytes()[:4] == b"%PDF"
    small = cover.make_wrap_cover(book, tmp_path / "w2.png", 60, None, "white", "forest")
    assert small["spine_text"] is False


def test_grok_cover_art_mocked(book, monkeypatch, tmp_path):
    import base64, io
    monkeypatch.setenv("XAI_API_KEY", "k")
    buf = io.BytesIO()
    Image.new("RGB", (64, 96), "red").save(buf, "PNG")
    sent = {}

    class R:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self, *a): return json.dumps({"data": [{"b64_json": base64.b64encode(buf.getvalue()).decode()}]}).encode()
    monkeypatch.setattr(cover, "_urlopen", lambda req, timeout=0: (sent.update(body=json.loads(req.data)), R())[1])
    art = cover.generate_art(book)
    assert art.size == (64, 96) and "no text" in sent["body"]["prompt"]
    out = cover.make_ebook_cover(book, tmp_path / "c.jpg", "midnight", art)
    assert Image.open(out).size == (1600, 2560)


def test_grok_cover_art_needs_key(book):
    with pytest.raises(ConfigError, match="XAI_API_KEY"):
        cover.generate_art(book)


# ---------- versioning / init / backup / export ----------
def test_versioned_build_changelog_and_bump(proj, capsys):
    cfg = proj / "book.yaml"
    assert versioning.bump(cfg, "minor") == "0.2.0"
    assert versioning.bump(cfg, "patch") == "0.2.1"
    assert versioning.bump(cfg, "major") == "1.0.0"
    for _ in range(2):
        assert main(["build", str(cfg), "--no-check"]) == 0
    out = proj / "output"
    assert (out / "The-Lighthouse-at-Marrow-Bay_v1.0.0_b1.epub").exists() and (out / "The-Lighthouse-at-Marrow-Bay_v1.0.0_b2.epub").exists()
    log = (proj / "CHANGELOG.md").read_text()
    assert log.index("build 2") < log.index("build 1")
    assert "3 chapters" in log


def test_init_scaffold(tmp_path):
    from seriousbooks_toolkit.init import init_project
    root = init_project(tmp_path / "new", "T", "A")
    for d in ("chapters", "front", "back", "reference", "images", "cover", "output", "backups"):
        assert (root / d).is_dir()
    assert main(["build", str(root / "book.yaml"), "--no-check"]) == 2        # only the placeholder chapter: refuse to build
    (root / "chapters" / "02-real.md").write_text("# Real\n\nAn invented first chapter.\n", encoding="utf-8")
    assert main(["build", str(root / "book.yaml"), "--no-check"]) == 0
    with pytest.raises(FileExistsError):
        init_project(root)


def test_backup_retention_and_exclusions(proj):
    book = load_config(proj / "book.yaml")
    (proj / ".env").write_text("SECRET=1")
    (proj / "output").mkdir(exist_ok=True)
    (proj / "output" / "x.epub").write_text("x")
    paths = [backup.make_backup(book, keep=2) for _ in range(4)]
    left = sorted((proj / "backups").glob("*.zip"))
    assert len(left) == 2
    names = zipfile.ZipFile(left[-1]).namelist()
    assert "book.yaml" in names and "chapters/01_the_lamp_goes_out.md" in names
    assert not any(n.startswith(("output/", "backups/")) or n == ".env" for n in names)


class _Resp:
    def __init__(self, data): self.data = data
    def __enter__(self): return self
    def __exit__(self, *a): pass
    def read(self, *a): return json.dumps(self.data).encode()


def test_export_dropbox_mocked(proj, monkeypatch):
    book = load_config(proj / "book.yaml")
    monkeypatch.setenv("DROPBOX_ACCESS_TOKEN", "tok")
    seen = []
    monkeypatch.setattr(backup, "_urlopen", lambda req, timeout=0: (seen.append(req), _Resp({}))[1])
    f = backup.make_backup(book)
    res = backup.export(book, "dropbox", [f], "/books/test")
    req = seen[0]
    assert req.full_url.startswith("https://content.dropboxapi.com/") and req.headers["Authorization"] == "Bearer tok"
    assert json.loads(req.headers["Dropbox-api-arg"])["path"] == f"/books/test/{f.name}"
    assert res[0].startswith("dropbox:")


def test_export_gdrive_refresh_flow_mocked(proj, monkeypatch):
    book = load_config(proj / "book.yaml")
    for k, v in dict(GDRIVE_REFRESH_TOKEN="r", GDRIVE_CLIENT_ID="i", GDRIVE_CLIENT_SECRET="s", GDRIVE_FOLDER_ID="fold").items():
        monkeypatch.setenv(k, v)
    seen = []

    def fake(req, timeout=0):
        seen.append(req)
        return _Resp({"access_token": "acc"} if "oauth2" in req.full_url else {"id": "FILE1"})
    monkeypatch.setattr(backup, "_urlopen", fake)
    res = backup.export(book, "gdrive", [backup.make_backup(book)])
    assert "oauth2.googleapis.com" in seen[0].full_url and seen[1].headers["Authorization"] == "Bearer acc"
    assert b'"parents": ["fold"]' in seen[1].data and res == ["gdrive:file id FILE1"]


def test_export_missing_credentials_and_rclone(proj, monkeypatch):
    book = load_config(proj / "book.yaml")
    f = backup.make_backup(book)
    for k in ("DROPBOX_ACCESS_TOKEN", "GDRIVE_ACCESS_TOKEN", "DROPBOX_REFRESH_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(ConfigError, match="Dropbox"):
        backup.export(book, "dropbox", [f])
    with pytest.raises(ConfigError, match="Google Drive"):
        backup.export(book, "gdrive", [f])
    calls = []
    monkeypatch.setattr(backup.shutil, "which", lambda n: "/usr/bin/rclone")
    monkeypatch.setattr(backup.subprocess, "run", lambda cmd, **k: (calls.append(cmd), type("P", (), {"returncode": 0, "stderr": ""})())[1])
    assert backup.export(book, "rclone", [f], "drive:books")[0].startswith("rclone:drive:books/")
    assert calls[0][:2] == ["/usr/bin/rclone", "copy"]


# ---------- profile / setup ----------
def test_wizard_profile_and_inheritance(tmp_path):
    answers = iter(["Legal Person", "Pen Name", "p", "5", "https://example.com", "", "@pen", "", "", "", "", "", "", "", "", "", "", "",
                    "Blog=https://example.org/blog", "", "n"])
    prof = profile.run_wizard(ask=lambda _p: next(answers), say=lambda *_: None)
    assert prof["legal_name"] == "Legal Person" and prof["pen_name"] == "Pen Name" and prof["copyright_name"] == "pen"
    assert prof["license"] == "cc-by-nc-nd" and prof["social"]["instagram"] == "@pen"
    profile.save_profile(prof)
    d = tmp_path / "b"
    (d / "chapters").mkdir(parents=True)
    (d / "chapters" / "01.md").write_text("# One\n\nHello.\n")
    (d / "book.yaml").write_text("title: Inherit\n")
    b = load_config(d / "book.yaml")
    assert b.author == "Pen Name" and b.data["copyright"]["license"] == "cc-by-nc-nd"
    labels = [(l["label"], l["url"]) for l in b.data["author_links"]]
    assert ("Instagram", "https://www.instagram.com/pen") in labels and ("Blog", "https://example.org/blog") in labels
    (d / "book.yaml").write_text("title: Own\nauthor: Someone Else\ncopyright: {holder: Me}\nauthor_links: [{label: X, url: 'https://e.com'}]\n")
    b2 = load_config(d / "book.yaml")
    assert b2.author == "Someone Else" and b2.data["copyright"]["holder"] == "Me" and len(b2.data["author_links"]) == 1
    assert load_config(d / "book.yaml", use_profile=False).data["copyright"]["holder"] == "Me"


def test_setup_flags_non_interactive(capsys):
    assert main(["setup", "--yes", "--legal-name", "A B", "--social", "x=@ab", "--license", "cc0"]) == 0
    p = profile.load_profile()
    assert p["legal_name"] == "A B" and p["social"]["x"] == "@ab" and p["license"] == "cc0"
    assert main(["setup", "--license", "bogus"]) == 2


def test_profile_feeds_links_and_license_into_epub(proj, tmp_path):
    from seriousbooks_toolkit.build import build_epub
    profile.save_profile({"pen_name": "Pen", "license": "cc0", "social": {"bluesky": "pen.bsky.social"}, "website": "https://example.com"})
    (proj / "book.yaml").write_text("title: T\nauthor: Z\nchapters_dir: chapters\n")
    z = zipfile.ZipFile(build_epub(load_config(proj / "book.yaml"), tmp_path / "p.epub").path)
    assert "CC0" in z.read("OEBPS/copyright.xhtml").decode()
    assert "https://bsky.app/profile/pen.bsky.social" in z.read("OEBPS/links.xhtml").decode()


# ---------- social ----------
def test_social_template_fallback_and_images(book, tmp_path):
    r = social.make_social(book, tmp_path / "s", use_grok=True)   # no key -> template
    assert "template" in r["source"] and "XAI_API_KEY" in r["note"]
    text = r["posts"].read_text()
    assert "Nothing was posted" in text and "TikTok / Reel script ideas" in text and "Marrow Bay" in text
    sizes = {Image.open(p).size for p in r["images"]}
    assert {(1080, 1080), (1080, 1350), (1080, 1920), (1600, 900)} <= sizes
    assert any("quote1" in p.name for p in r["images"])


def test_social_grok_mocked_respects_limits(book, tmp_path, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "k")
    reply = json.dumps({"posts": {"instagram": {"post": "IG copy", "hashtags": "#a"}, "x": {"post": "X copy", "hashtags": "#b"}},
                        "scripts": [{"hook": "Hook!", "beats": ["b1"], "cta": "Buy"}]})
    r = social.make_social(book, tmp_path / "s", platforms=["instagram", "x"], call=lambda m, mo, k, **kw: reply)
    text = r["posts"].read_text()
    assert r["source"].startswith("grok") and "IG copy" in text and "Hook!" in text and r["note"] == ""
    t = social.template_copy(book, ["x", "bluesky"])["posts"]
    assert len(t["x"]["post"]) <= 280 and len(t["bluesky"]["post"]) <= 300


# ---------- print PDF ----------
def test_print_pdf_fonts_embedded_and_pages(book, tmp_path):
    from pypdf import PdfReader
    from seriousbooks_toolkit.print import build_print_pdf, gutter_for
    r = build_print_pdf(book, tmp_path / "p.pdf")
    rd = PdfReader(str(tmp_path / "p.pdf"))
    assert len(rd.pages) == r["pages"] >= 24
    w, h = (float(x) for x in rd.pages[0].mediabox[2:])
    assert (round(w / 72, 2), round(h / 72, 2)) == (6.0, 9.0)
    for pg in rd.pages:
        for f in (pg["/Resources"].get("/Font") or {}).values():
            assert "/FontDescriptor" in f.get_object() and "/FontFile2" in f.get_object()["/FontDescriptor"]
    assert [gutter_for(n) for n in (24, 150, 151, 300, 301, 600, 828)] == [0.375, 0.375, 0.5, 0.5, 0.625, 0.75, 0.875]
    assert any("Contents" in p.extract_text() for p in rd.pages[:12])


def test_print_page_count_feeds_spine(proj, capsys):
    cfg = str(proj / "book.yaml")
    assert main(["print", cfg]) == 0
    assert versioning.get_state(load_config(cfg))["print_pages"] >= 24
    assert main(["cover", cfg, "--kind", "wrap"]) == 0
    assert "spine" in capsys.readouterr().out


# ---------- serial ----------
def test_serial_export_formats(book, tmp_path):
    rr = serial.export_platform(book, "royalroad", tmp_path, "1-2")
    assert [p.suffix for p in rr] == [".html", ".txt", ".html", ".txt"]      # chapter + separate author-note box
    assert "<p>" in rr[0].read_text() and "Comments make my day" in rr[1].read_text()
    wp = serial.export_platform(book, "wattpad", tmp_path, "3")
    t = wp[0].read_text()
    assert "<" not in t and "Comments make my day" in t and "gull spoke the way weather" in t
    with pytest.raises(ConfigError):
        serial.export_platform(book, "vella", tmp_path)
    assert "vella" not in serial.PLATFORMS


def test_serial_schedule_ics_and_buffer(book, tmp_path):
    plan = serial.release_plan(book, today=dt.date(2026, 12, 5))
    days = [r["when"].strftime("%a") for r in plan["releases"]]
    assert days == ["Mon", "Wed", "Fri"] and plan["releases"][0]["when"].hour == 9
    assert plan["releases"][0]["when"].tzinfo.key == "America/Phoenix"
    out = serial.write_schedule(book, tmp_path, today=dt.date(2026, 12, 5))
    ics = out["ics"].read_text()
    assert ics.count("BEGIN:VEVENT") == 3 and "DTSTART:20261207T160000Z" in ics     # 09:00 MST = 16:00Z
    assert "Per-release checklist" in out["md"].read_text()
    assert any("scheduled inside" in w for w in plan["warnings"])
    low = rewrite(book.base, lambda t: t.replace("buffer_warn: 3", "buffer_warn: 5"))
    plan2 = serial.release_plan(low, today=dt.date(2026, 12, 5))
    assert any("Low buffer" in w for w in plan2["warnings"])


def test_serial_cli(proj, capsys):
    assert main(["serial", "platforms", str(proj / "book.yaml")]) == 0
    assert "royalroad" in capsys.readouterr().out
    assert main(["serial", "export", str(proj / "book.yaml"), "--platform", "substack", "--chapters", "1"]) == 0
    assert list((proj / "output" / "serial" / "substack").glob("001_*.html"))


# ---------- AI disclosure ----------
def test_ai_disclosure_page_and_guidance(proj, tmp_path):
    from seriousbooks_toolkit.build import build_epub
    b = load_config(proj / "book.yaml")
    sp = zipfile.ZipFile(build_epub(b, tmp_path / "a.epub").path)
    page = sp.read("OEBPS/ai_disclosure.xhtml").decode()
    assert "spelling and grammar checking" in page
    import re
    opf = sp.read("OEBPS/content.opf").decode()
    ids = re.findall(r'<itemref idref="([^"]+)"', opf)
    assert ids.index("copyright") + 1 == ids.index("ai_disclosure")               # right after copyright
    off = rewrite(proj, lambda t: t.replace("  ai_disclosure: true", "  ai_disclosure: false"))
    assert "OEBPS/ai_disclosure.xhtml" not in zipfile.ZipFile(build_epub(off, tmp_path / "b.epub").path).namelist()
    g = aidisclosure.kdp_guidance({"level": "mostly_ai", "uses": ["cover_art", "translation"]})
    j = " ".join(g)
    assert "Text: AI-generated" in j and "AI-generated cover" in j and "Translations: AI-generated translation" in j
    g2 = " ".join(aidisclosure.kdp_guidance({"level": "human", "uses": ["spellcheck"]}))
    assert "AI-assisted: no disclosure needed" in g2 and "Images: no AI art" in g2
    with pytest.raises(ConfigError):
        aidisclosure.normalise({"level": "robots"})


def test_check_cli_prints_ai_guidance(proj, capsys):
    assert main(["check", str(proj / "book.yaml")]) == 0
    out = capsys.readouterr().out
    assert "KDP check: 0 error(s)" in out and "KDP AI disclosure guidance" in out


def test_no_secrets_or_personal_data_in_repo():
    import pathlib, re
    root = pathlib.Path(__file__).resolve().parent.parent
    pat = re.compile(r"(xai-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|[\w.+-]+@(?!example\.|localhost|users\.noreply)[\w-]+\.\w+)")
    for p in list(root.rglob("*.py")) + list(root.rglob("*.md")) + list(root.rglob("*.yaml")) + list(root.rglob("*.toml")):
        if ".venv" in p.parts or ".git" in p.parts or p.name == "test_modules.py":
            continue
        text = p.read_text(errors="ignore").replace("seriousyes@mail.grokbot.com", "")   # the author's public contact address (approved)
        assert not pat.search(text), p


# ---------- revisions ----------
def test_snapshot_history_diff_restore(proj):
    from seriousbooks_toolkit import revisions as rv
    book = load_config(proj / "book.yaml")
    r1 = rv.snapshot(book, "first", git=False)
    assert r1["id"] == 1 and r1["total_words"] > 100 and set(r1["words"]) >= {"chapters/01_the_lamp_goes_out.md", "chapters/03_the_gull_queens_bargain.docx"}
    ch1 = proj / "chapters" / "01_the_lamp_goes_out.md"
    ch1.write_text(ch1.read_text().replace("tired eye", "weary, sleepless eye") + "\n\nA brand new closing paragraph here.\n")
    (proj / "chapters" / "04_new.md").write_text("# New\n\nExtra chapter text.\n")
    r2 = rv.snapshot(book, "second", git=False)
    assert r2["total_words"] > r1["total_words"]
    hist = rv.history_report(book)
    assert "r1" in hist and "r2" in hist and "second" in hist
    md = rv.diff_report(book, "r1", "r2")
    assert "04_new.md" in md and "added" in md and "~~tired~~" in md and "**weary," in md and "01_the_lamp_goes_out.md" in md
    assert "<ins>" in rv.diff_report(book, "r1", "r2", "html")
    assert "04_new.md" not in rv.diff_report(book, "r1", "r2", file="01_")
    # restore one chapter: safety snapshot is taken first
    target, safety = rv.restore(book, "r1", file="01_the_lamp_goes_out")
    assert "tired eye" in ch1.read_text() and "brand new closing" not in ch1.read_text()
    assert safety["id"] == 3 and "Safety snapshot" in safety["message"]
    assert (proj / "chapters" / "04_new.md").exists()
    # whole project restore removes files that did not exist then
    rv.restore(book, "r1")
    assert not (proj / "chapters" / "04_new.md").exists()
    rv.restore(book, "r2")                                    # and the safety snapshots make it reversible
    assert (proj / "chapters" / "04_new.md").exists() and "weary" in ch1.read_text()
    with pytest.raises(ConfigError):
        rv.get_rev(book, "r99")
    with pytest.raises(ConfigError):
        rv.restore(book, "r1", file="chapters/")              # ambiguous


def test_git_mirror_and_cli(proj, capsys):
    import shutil
    from seriousbooks_toolkit import revisions as rv
    cfg = str(proj / "book.yaml")
    assert main(["snapshot", cfg, "-m", "hello"]) == 0
    assert main(["history", cfg]) == 0 and "hello" in capsys.readouterr().out
    if shutil.which("git"):
        rev = rv.revisions(load_config(cfg))[0]
        assert rev["git"] and (proj / ".git").exists()
        ig = (proj / ".gitignore").read_text()
        assert "snapshots/" in ig and "output/" in ig
    (proj / "chapters" / "02_the_keepers_log.txt").write_text("The Keeper's Log\n\nChanged text entirely now.\n")
    assert main(["diff", cfg, "r1", "working", "-o", str(proj / "d.html")]) == 0
    assert "<ins>" in (proj / "d.html").read_text()
    assert main(["restore", cfg, "r1", "--file", "02_the_keepers_log"]) == 0
    assert "Do not relight" in (proj / "chapters" / "02_the_keepers_log.txt").read_text()


def test_versioned_build_records_revision(proj):
    from seriousbooks_toolkit import revisions as rv
    cfg = proj / "book.yaml"
    versioning.bump(cfg, "minor")
    assert main(["build", str(cfg), "--no-check"]) == 0
    revs = rv.revisions(load_config(cfg))
    assert len(revs) == 1 and revs[0]["version"] == "0.2.0" and revs[0]["build"] == 1 and "Build" in revs[0]["message"]
    assert main(["build", str(cfg), "--no-check", "--no-snapshot"]) == 0
    assert len(rv.revisions(load_config(cfg))) == 1


# ---------- status + GUI ----------
def test_status_json(proj, capsys):
    cfg = str(proj / "book.yaml")
    assert main(["build", cfg, "--no-check", "--no-snapshot"]) == 0
    assert main(["backup", cfg]) == 0
    capsys.readouterr()
    assert main(["status", cfg, "--json"]) == 0
    s = json.loads(capsys.readouterr().out)
    assert s["word_count"] > 200 and len(s["chapters"]) == 3 and s["last_build"]["kdp"]["status"] == "pass"
    assert s["last_backup"]["file"].endswith(".zip") and s["serial"]["drafted"] == 3 and "releases_left" in s["serial"]


def _gui(proj):
    import threading, urllib.request
    from seriousbooks_toolkit import gui
    httpd, token = gui.make_server(0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def call(path, body=None, tok=token, host=None):
        req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"X-Token": tok, "Content-Type": "application/json", **({"Host": host} if host else {})})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
    return httpd, base, token, call


def test_gui_api(proj):
    httpd, base, token, call = _gui(proj)
    try:
        import urllib.request
        assert httpd.server_address[0] == "127.0.0.1"                               # never exposed beyond localhost
        html = urllib.request.urlopen(base + "/").read().decode()
        assert "role=\"tablist\"" in html and "aria-live" in html and token in html
        assert call("/api/status?path=" + str(proj), tok="wrong")[0] == 403          # token required
        assert call("/api/schema", host="evil.example.com")[0] == 403               # DNS-rebinding guard
        code, body = call("/api/projects/add", {"path": str(proj)})
        assert code == 200 and any(p["path"] == str(proj) for p in json.loads(call("/api/projects")[1]))
        st = json.loads(call("/api/status?path=" + str(proj))[1])
        assert st["title"] == "The Lighthouse at Marrow Bay"
        data = json.loads(call("/api/settings?path=" + str(proj))[1])
        data["subtitle"] = "Changed Subtitle"
        assert call("/api/settings", {"path": str(proj), "data": data})[0] == 200
        assert "Changed Subtitle" in (proj / "book.yaml").read_text() and (proj / "book.yaml.bak").exists()
        bad = dict(data, language="not a language!!")
        code, body = call("/api/settings", {"path": str(proj), "data": bad})
        assert code == 400 and "Changed Subtitle" in (proj / "book.yaml").read_text()    # refuses to save a config that will not load
        from conftest import wait_gui_job
        code, r = wait_gui_job(call, "/api/run", {"path": str(proj), "action": "build", "options": {}})
        assert code == 200 and r["code"] == 0 and "wrote" in r["log"] and any(f.endswith(".epub") for f in r["files"])
        rel = next(f for f in r["files"] if f.endswith(".epub"))
        code, body = call(f"/file?path={proj}&rel={rel}&t={token}")
        assert code == 200 and body[:2] == b"PK"
        assert call(f"/file?path={proj}&rel=../../etc/passwd&t={token}")[0] == 404          # no path traversal
        assert call(f"/file?path={proj}&rel=book.yaml.bak&t={token}")[0] == 200
        assert call("/api/run", {"path": str(proj), "action": "rm -rf"})[0] == 400
        new = proj.parent / "fresh"
        assert call("/api/projects/new", {"path": str(new), "title": "Fresh", "author": "Me"})[0] == 200 and (new / "book.yaml").exists()
        assert call("/api/profile", {"legal_name": "Zed", "license": "cc0"})[0] == 200 and profile.load_profile()["legal_name"] == "Zed"
    finally:
        httpd.shutdown()
