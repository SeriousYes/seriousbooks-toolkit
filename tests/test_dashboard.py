import pytest
"""Dashboard extras on /api/status: chapter bands, output files, review highlights."""
import json

from seriousbooks_toolkit.config import load_config
from seriousbooks_toolkit.status import list_output_files, normalize_output_rel, parse_review_report, project_status
from seriousbooks_toolkit.wordcount import book_words, chapter_words
from seriousbooks_toolkit.convert import load_chapter


SAMPLE_REVIEW = """# Draft review: Harbor Night

12 chapters, about 1,000 words. Checks run: aiisms, phrases, plot, repeats, timeline.

## Most repeated words

Stopwords and words under 4 letters excluded.

| Word | Count | Where |
|---|---|---|
| lantern | 8 | ch1 x4, ch2 x4 |
| harbor | 5 | ch1 x2, ch3 x3 |
| wind | 2 | ch2 x2 |

### Per chapter

- **ch1 Night Watch:** lantern (4), harbor (2)
- **ch2 The Dock:** lantern (4), wind (2)

## Repeated phrases (2-5 words)

Phrases used at least 3 times, not starting or ending on a stopword.

| Phrase | Count | Where |
|---|---|---|
| old harbor bell | 4 | ch1 x2, ch3 x2 |
| north wind | 3 | ch2 x3 |

## AI-ism detector

48 phrases checked.

- **ch2 The Dock:** 2 hit(s): a testament to x1, couldn't help but x1
  - ...was a testament to patience...

Total: 2 hit(s).

## Timeline continuity (Grok, suggestions)

Drafted by `grok-test` from per-chapter digests. Verify each item before changing anything.

- **ch1, ch2:** The bell rings at dusk in chapter 1 and at noon the same day in chapter 2.
  - Suggestion: Pick one time of day for the first bell.
- **ch4:** Two days pass, then the next scene is still "that evening."

## Plot holes and inconsistencies (Grok, suggestions)

Drafted by `grok-test` from per-chapter digests. Verify each item before changing anything.

- **ch3:** Mira leaves the key on the hook, then unlocks the door with it in her pocket.
  - Suggestion: Show her picking the key back up.
- **general:** The stray dog is named Patch in one chapter and Pip in another.

## Chapters Grok could not read

Grok gave an empty or unreadable answer for these chapters twice.

- Chapter 11: The Last Light (no answer)
- Chapter 12: Homecoming (the answer was not in the expected format)
"""


def test_parse_review_report_counts_and_highlights():
    r = parse_review_report(SAMPLE_REVIEW)
    assert r["counts"]["repeated_words"] == 3
    assert r["counts"]["repeated_phrases"] == 2
    assert r["counts"]["aiisms"] == 2
    assert r["counts"]["timeline"] == 2
    assert r["counts"]["plot"] == 2
    assert r["counts"]["unread"] == 2
    texts = [h["text"] for h in r["highlights"]]
    assert any("bell rings at dusk" in t for t in texts)
    assert any("key on the hook" in t for t in texts)
    assert all("Suggestion:" not in h["text"] for h in r["highlights"])
    assert r["highlights"][0]["where"] == "ch1, ch2"
    assert len(r["highlights"]) <= 5


def test_parse_review_empty_and_none_found():
    text = """# Draft review: Quiet Book

## Most repeated words

| Word | Count | Where |
|---|---|---|

## Repeated phrases (2-5 words)

None found.

## AI-ism detector

No hits.

Total: 0 hit(s).

## Timeline continuity (Grok, suggestions)

Nothing flagged.

## Plot holes and inconsistencies (Grok, suggestions)

Nothing flagged.
"""
    r = parse_review_report(text)
    assert r["counts"] == {
        "timeline": 0, "plot": 0, "repeated_words": 0,
        "repeated_phrases": 0, "aiisms": 0, "unread": 0,
    }
    assert r["highlights"] == []


def test_parse_review_never_crashes():
    assert parse_review_report("")["counts"]["timeline"] == 0
    assert parse_review_report("just some loose text\n## Not a known heading\n- item")["highlights"] == []
    weird = "# Review\n## Timeline continuity\n- **only-bold-no-text:**\n## AI-ism detector\nTotal: not-a-number hit(s).\n"
    r = parse_review_report(weird)
    assert "counts" in r and "highlights" in r
    # unreadable Total falls back to bullet count (none here)
    assert r["counts"]["aiisms"] == 0


def test_status_review_and_files(tmp_path):
    (tmp_path / "book.yaml").write_text(
        "title: Harbor Night\nauthor: Sam Example\nchapters: chapters\n", encoding="utf-8"
    )
    ch = tmp_path / "chapters"
    ch.mkdir()
    # Invented sample text only. Lengths chosen so ch2 is well above average and ch3 well below.
    (ch / "01.md").write_text("# Dock\n\n" + ("The old bell rang once. " * 20), encoding="utf-8")
    (ch / "02.md").write_text("# Storm\n\n" + ("Rain hit the roof and the shutters banged. " * 22), encoding="utf-8")
    (ch / "03.md").write_text("# Dawn\n\nA short last scene.\n", encoding="utf-8")
    out = tmp_path / "output"
    out.mkdir()
    (out / "Harbor-Night.epub").write_bytes(b"PK fake-epub")
    (out / "review-report.md").write_text(SAMPLE_REVIEW, encoding="utf-8")
    (out / "grok-blurb.md").write_text("# Blurb draft\n\nA quiet harbor town.\n", encoding="utf-8")
    (out / ".grok-cache").mkdir()
    (out / ".grok-cache" / "digest.json").write_text("{}", encoding="utf-8")
    (out / "scratch.tmp").write_text("temp", encoding="utf-8")
    (out / "notes.bak").write_text("bak", encoding="utf-8")
    (out / ".hidden.md").write_text("nope", encoding="utf-8")
    (out / "serial").mkdir()
    (out / "serial" / "schedule.md").write_text("# Schedule\n", encoding="utf-8")

    book = load_config(tmp_path / "book.yaml", use_profile=False)
    total, rows = book_words(book)
    s = project_status(book)
    assert s["word_count"] == total == sum(r["words"] for r in rows)
    assert abs(s["words_average"] - total / 3) < 1e-9
    # Same rule as chapter_words (titles and scene-break marks are not counted)
    for row, path in zip(rows, sorted(ch.glob("*.md"))):
        assert row["words"] == chapter_words(load_chapter(path))
    bands = {c["title"]: c["band"] for c in s["chapters"]}
    assert bands["Storm"] == "high"
    assert bands["Dawn"] == "low"
    assert bands["Dock"] == "avg"
    names = {f["name"] for f in s["output_files"]}
    rels = {f["rel"] for f in s["output_files"]}
    assert names == {"Harbor-Night.epub", "review-report.md", "grok-blurb.md", "schedule.md"}
    assert "output/serial/schedule.md" in rels
    assert all(not f["rel"].startswith("output/.") for f in s["output_files"])
    assert s["output_files"][0]["modified"] >= s["output_files"][-1]["modified"]
    assert all("size_bytes" in f and "modified" in f for f in s["output_files"])
    rev = s["review"]
    assert rev["rel"] == "output/review-report.md" and rev["modified"]
    assert rev["counts"]["timeline"] == 2 and rev["counts"]["unread"] == 2
    assert rev["highlights"] and "error" not in rev


def test_status_review_missing_and_unreadable(tmp_path):
    (tmp_path / "book.yaml").write_text("title: Empty Dock\nauthor: Sam Example\nchapters: chapters\n", encoding="utf-8")
    (tmp_path / "chapters").mkdir()
    (tmp_path / "chapters" / "01.md").write_text("# One\n\nHello there friend.\n", encoding="utf-8")
    book = load_config(tmp_path / "book.yaml", use_profile=False)
    s = project_status(book)
    assert s["review"] is None and s["output_files"] == []
    out = tmp_path / "output"
    out.mkdir()
    (out / "review-report.md").write_bytes(b"\xff\xfe not text at all \x00")
    s2 = project_status(book)
    # errors="replace" still yields a string, so parse should return a summary, not crash
    assert s2["review"] is not None
    assert "counts" in s2["review"]


def test_gui_status_includes_dashboard_fields(proj):
    from test_modules import _gui
    (proj / "output").mkdir()
    (proj / "output" / "review-report.md").write_text(SAMPLE_REVIEW, encoding="utf-8")
    (proj / "output" / "notes.tmp").write_text("skip", encoding="utf-8")
    httpd, base, token, call = _gui(proj)
    try:
        st = json.loads(call("/api/status?path=" + str(proj))[1])
        assert st["title"] == "The Lighthouse at Marrow Bay"
        assert "words_average" in st and "output_files" in st and "review" in st
        assert st["review"]["counts"]["plot"] == 2
        assert {f["name"] for f in st["output_files"]} == {"review-report.md"}
        assert all(c.get("band") in {"high", "low", "avg"} for c in st["chapters"])
    finally:
        httpd.shutdown()


def test_many_chapters_stay_banded(tmp_path):
    (tmp_path / "book.yaml").write_text("title: Long Watch\nauthor: Sam Example\nchapters: chapters\n", encoding="utf-8")
    ch = tmp_path / "chapters"
    ch.mkdir()
    # 33 short invented chapters; a few are much longer or shorter than the rest.
    for i in range(1, 34):
        if i == 7:
            body = "A much longer invented chapter with many repeated sentences. " * 30
        elif i == 20:
            body = "End."
        else:
            body = "The watch bell rang in the dark. " * 4
        (ch / f"{i:02d}.md").write_text(f"# Chapter {i}\n\n{body}\n", encoding="utf-8")
    s = project_status(load_config(tmp_path / "book.yaml", use_profile=False))
    assert len(s["chapters"]) == 33
    assert s["chapters"][6]["band"] == "high"
    assert s["chapters"][19]["band"] == "low"
    assert s["chapters"][0]["band"] == "avg"


def test_kdp_issues_include_cover_ratio_fix(tmp_path):
    from PIL import Image
    import io
    from seriousbooks_toolkit import kdp
    from seriousbooks_toolkit.config import load_config
    (tmp_path / "book.yaml").write_text("title: Short Cover\nauthor: Sam Example\nchapters: chapters\ncover: cover.jpg\n", encoding="utf-8")
    (tmp_path / "chapters").mkdir()
    (tmp_path / "chapters" / "01.md").write_text("# One\n\nHello there friend.\n", encoding="utf-8")
    Image.new("RGB", (1000, 1200), (200, 40, 40)).save(tmp_path / "cover.jpg", "JPEG")
    # status issues come from the EPUB check; the cover file itself carries the fix id
    hits = [f for f in kdp.check_cover((tmp_path / "cover.jpg").read_bytes(), (tmp_path / "cover.jpg").stat().st_size) if f.fix == "cover-ratio"]
    assert hits and "1000 x 1200 px" in hits[0].msg


def test_fit_kdp_cover_keeps_original(tmp_path):
    from PIL import Image
    from seriousbooks_toolkit.cover import fit_kdp_cover, kdp_fit_size
    from seriousbooks_toolkit.config import load_config
    from seriousbooks_toolkit.cli import main
    (tmp_path / "book.yaml").write_text("title: Short Cover\nauthor: Sam Example\nchapters: chapters\ncover: art.jpg\n", encoding="utf-8")
    (tmp_path / "chapters").mkdir()
    (tmp_path / "chapters" / "01.md").write_text("# One\n\nHello there friend.\n", encoding="utf-8")
    src = tmp_path / "art.jpg"
    Image.new("RGB", (1000, 1200), (220, 30, 30)).save(src, "JPEG")
    before = src.read_bytes()
    book = load_config(tmp_path / "book.yaml", use_profile=False)
    r = fit_kdp_cover(book, use=False)
    assert r["ok"] and r["width"] == 1600 and r["height"] == 2560
    dest = tmp_path / r["rel"]
    assert dest.is_file() and dest.name == "cover-kdp-1600x2560.jpg"
    assert src.read_bytes() == before
    im = Image.open(dest)
    assert im.size == (1600, 2560)
    # mid-band should stay close to the original red; the backdrop is darkened
    mid = im.getpixel((800, 1280))
    top = im.getpixel((800, 20))
    assert mid[0] > 180 and mid[1] < 80
    assert top[0] < mid[0]
    # existing dest is not overwritten
    dest.write_bytes(b"keep")
    r2 = fit_kdp_cover(load_config(tmp_path / "book.yaml", use_profile=False), use=False)
    assert r2["rel"].endswith("cover-kdp-1600x2560-2.jpg")
    assert dest.read_bytes() == b"keep"
    assert kdp_fit_size(2000, 2000) == (2000, 3200)
    # CLI --use updates the yaml and keeps a non-destructive path (no .bak from CLI)
    assert main(["cover", str(tmp_path / "book.yaml"), "--fit-kdp", "--use", "--no-profile"]) == 0
    text = (tmp_path / "book.yaml").read_text(encoding="utf-8")
    assert "cover-kdp-" in text and src.is_file()


def test_gui_fit_kdp_and_settings_backup(proj):
    from PIL import Image
    from test_modules import _gui
    from seriousbooks_toolkit.gui import write_settings, read_settings
    Image.new("RGB", (800, 800), (30, 80, 180)).save(proj / "cover" / "short.jpg", "JPEG")
    yaml = (proj / "book.yaml").read_text(encoding="utf-8")
    (proj / "book.yaml").write_text(yaml + "\ncover: cover/short.jpg\n", encoding="utf-8")
    httpd, base, token, call = _gui(proj)
    try:
        code, body = call("/api/cover", {"path": str(proj), "action": "fit-kdp"})
        assert code == 200
        r = json.loads(body)
        assert r["ok"] and r["width"] == 1600 and r["height"] == 2560
        assert (proj / r["rel"]).is_file() and (proj / "cover" / "short.jpg").is_file()
        data = json.loads(call("/api/settings?path=" + str(proj))[1])
        data["cover"] = r["rel"]
        assert call("/api/settings", {"path": str(proj), "data": data})[0] == 200
        assert (proj / "book.yaml.bak").exists()
        assert r["rel"] in (proj / "book.yaml").read_text(encoding="utf-8")
        assert "short.jpg" in (proj / "book.yaml.bak").read_text(encoding="utf-8")
    finally:
        httpd.shutdown()


def test_serial_paste_pack_and_api(proj):
    from seriousbooks_toolkit.serial import paste_pack
    from seriousbooks_toolkit.config import load_config
    from test_modules import _gui
    book = load_config(proj / "book.yaml")
    pack = paste_pack(book, "royalroad")
    assert pack["fmt"] == "html" and pack["name"] == "Royal Road"
    assert {p["id"] for p in pack["platforms"]} >= {"royalroad", "scribblehub"}
    assert len(pack["chapters"]) == 3
    ch = pack["chapters"][0]
    assert ch["title"] and "<p>" in ch["body"] and "<" not in ch["plain"].replace("\n", "")
    assert "Comments make my day" in (ch["post"] or "")
    sh = paste_pack(book, "scribblehub")
    assert sh["fmt"] == "txt" and "<p>" not in sh["chapters"][0]["body"]
    httpd, base, token, call = _gui(proj)
    try:
        code, body = call("/api/serial?path=" + str(proj) + "&platform=royalroad")
        assert code == 200
        data = json.loads(body)
        assert data["chapters"][0]["title"] == pack["chapters"][0]["title"]
        assert data["chapters"][0]["post"]
        code, body = call("/api/serial?path=" + str(proj) + "&platform=not-a-site")
        assert code == 400
    finally:
        httpd.shutdown()


def test_current_job_new_files_and_busy_error(proj):
    import time
    from seriousbooks_toolkit import gui
    from seriousbooks_toolkit.config import ConfigError
    from test_modules import _gui
    (proj / "output").mkdir(exist_ok=True)
    (proj / "output" / "older.txt").write_text("old", encoding="utf-8")
    httpd, base, token, call = _gui(proj)
    try:
        def fn():
            time.sleep(0.4)
            (proj / "output" / "fresh.txt").write_text("new", encoding="utf-8")
            return 0, None
        job_id = gui.start_job(fn, name="review-grok", files_root=proj)
        snap = json.loads(call("/api/job")[1])
        assert snap["running"] is True and snap["name"] == "review-grok" and snap["job"] == job_id
        with pytest.raises(ConfigError, match=r"Another task is still running \(review grok\)"):
            gui.start_job(lambda: (0, None), name="build", files_root=proj)
        # Viewing and downloading files is not blocked while a job runs.
        code, body = call(f"/file?path={proj}&rel=output/older.txt&t={token}")
        assert code == 200 and body == b"old"
        st = json.loads(call("/api/status?path=" + str(proj))[1])
        assert st["title"]
        done = gui.wait_job(job_id, timeout=5)
        assert done["done"] and "output/fresh.txt" in (done.get("new_files") or [])
        assert "output/older.txt" not in (done.get("new_files") or [])
        after = json.loads(call("/api/job")[1])
        assert after["done"] is True and after["job"] == job_id
    finally:
        httpd.shutdown()

def test_list_output_files_skips_dot_segments_and_normalizes_windows_rels(tmp_path):
    """Dot-folders, .gitkeep, and *.bak stay off the list; Windows slashes become POSIX."""
    out = tmp_path / "output"
    (out / ".grok-cache").mkdir(parents=True)
    (out / ".grok-cache" / "a1b2c3.json").write_text("{}", encoding="utf-8")
    (out / ".chapter-backups").mkdir()
    (out / ".chapter-backups" / "01.md.20261207.bak").write_text("# old", encoding="utf-8")
    (out / ".gitkeep").write_text("", encoding="utf-8")
    (out / "notes.bak").write_text("bak", encoding="utf-8")
    (out / "scratch.tmp").write_text("temp", encoding="utf-8")
    (tmp_path / "cover").mkdir()
    (tmp_path / "cover" / ".gitkeep").write_text("", encoding="utf-8")
    (out / "review-report.md").write_text("# Review\n", encoding="utf-8")
    (out / "serial").mkdir()
    (out / "serial" / "schedule.md").write_text("# Schedule\n", encoding="utf-8")
    older = out / "older.txt"
    older.write_text("old", encoding="utf-8")
    newer = out / "newer.txt"
    newer.write_text("new", encoding="utf-8")
    import os, time
    now = time.time()
    os.utime(older, (now - 60, now - 60))
    os.utime(newer, (now, now))

    files = list_output_files(tmp_path)
    rels = [f["rel"] for f in files]
    names = [f["name"] for f in files]
    assert all("\\" not in r for r in rels)
    assert all(r.startswith("output/") and "/" in r for r in rels)
    assert "output/review-report.md" in rels
    assert "output/serial/schedule.md" in rels
    assert "output/newer.txt" in rels and "output/older.txt" in rels
    assert rels == sorted(rels, key=lambda r: next(f["modified"] for f in files if f["rel"] == r), reverse=True)
    for junk in (
        "a1b2c3.json",
        "01.md.20261207.bak",
        ".gitkeep",
        "notes.bak",
        "scratch.tmp",
    ):
        assert junk not in names
    assert not any(".grok-cache" in r or ".chapter-backups" in r or ".gitkeep" in r for r in rels)

    assert normalize_output_rel("output\\review-report.md") == "output/review-report.md"
    assert normalize_output_rel("output\\serial\\schedule.md") == "output/serial/schedule.md"
    assert normalize_output_rel("output\\.grok-cache\\a1b2c3.json") is None
    assert normalize_output_rel("output\\.chapter-backups\\01.md.20261207.bak") is None
    assert normalize_output_rel("cover\\.gitkeep") is None
    assert normalize_output_rel("output\\notes.bak") is None
    assert normalize_output_rel("output\\.gitkeep") is None
