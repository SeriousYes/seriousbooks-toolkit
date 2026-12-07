"""Grok helpers (blurb, synopsis, bible). The API is always mocked; no key is real."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from seriousbooks_toolkit import grok
from seriousbooks_toolkit.cli import main

REPLIES = {
    "listing": {"description": "A lamp goes dark.", "keywords": ["a", "b", "c", "d", "e", "f", "g"],
               "tagline": "Dark lamp.", "short_blurb": "Short.", "characters": [{"name": "Wren", "description": "Apprentice."}]},
    "blurb": {"back_cover": "A keeper. A dark lamp. One night.", "short_blurb": "Short one.", "tagline": "Keep the light.",
              "hooks": ["Hook A", "Hook B", "Hook C"]},
    "synopsis": {"chapters": [{"title": "The Lamp Goes Out", "summary": "The lamp fails."}],
                 "synopsis_short": "Short synopsis.", "synopsis_full": "Full synopsis with the ending."},
    "bible": {"characters": [{"name": "Wren Tolliver", "role": "apprentice keeper", "description": "Stubborn.", "relationships": "Mentored by the old keeper."}],
              "places": [{"name": "Marrow Bay", "description": "Foggy harbour."}],
              "terms": [{"term": "Lamp oil", "definition": "What keeps the light."}],
              "timeline": ["Lamp goes out", "Wren climbs"], "open_threads": ["Who cut the wick?"]},
}


def _fake(task, seen):
    def call(messages, model, key, **kw):
        seen.update(model=model, key=key, system=messages[0]["content"], prompt=messages[1]["content"])
        return json.dumps(REPLIES[task])
    return call


@pytest.mark.parametrize("task", ["blurb", "synopsis", "bible"])
def test_helpers_write_review_files(book, monkeypatch, task):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    seen = {}
    out = grok.run_task(book, task, model="grok-test", call=_fake(task, seen))
    assert out.endswith(f"grok-{task}.md") and str(book.base / "output") in out
    txt = open(out, encoding="utf-8").read()
    assert "Nothing here has been applied" in txt and seen["key"] == "test-key-not-real"
    assert "MANUSCRIPT:" in seen["prompt"] and book.title in seen["prompt"]
    if task == "blurb":
        assert "## Back cover" in txt and "- Hook C" in txt
    if task == "synopsis":
        assert "The Lamp Goes Out" in seen["prompt"] and "1. **The Lamp Goes Out**: The lamp fails." in txt
        assert "includes the ending" in txt
    if task == "bible":
        assert "**Wren Tolliver** (apprentice keeper)" in txt and "dramatis_personae:" in txt and "glossary:" in txt
        assert 'term: "Lamp oil"' in txt and "Who cut the wick?" in txt


def test_helpers_need_key_and_valid_task(book):
    with pytest.raises(grok.GrokError, match="XAI_API_KEY is not set"):
        grok.run_task(book, "blurb")
    with pytest.raises(grok.GrokError, match="unknown Grok task"):
        grok.run_task(book, "poem")


def test_cli_task_flag(proj, monkeypatch, capsys, tmp_path):
    assert main(["grok", str(proj), "--task", "bible", "-o", str(tmp_path / "b.md")]) == 3     # no key: clean exit
    assert "XAI_API_KEY" in capsys.readouterr().err
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    monkeypatch.setattr(grok, "call_api", _fake("blurb", {}))
    monkeypatch.setattr(grok.run_task, "__defaults__", (None, None, grok.call_api))
    assert main(["grok", str(proj), "--task", "blurb", "-o", str(tmp_path / "b.md")]) == 0
    assert "Keep the light." in (tmp_path / "b.md").read_text(encoding="utf-8")


def test_progress_wait_message_uses_elapsed_and_chars():
    assert grok.format_elapsed(45) == "45s"
    assert grok.format_elapsed(90) == "1m30s"
    assert grok.format_elapsed(60) == "1m"
    assert grok.format_progress_wait(90, 4200) == "Still waiting on Grok... 1m30s, 4,200 characters so far"
    assert grok.format_progress_wait(45, 0) == "Still waiting on Grok... 45s"


@pytest.mark.parametrize("task", ["listing", "blurb", "synopsis", "bible"])
def test_drafts_use_stream_and_long_idle_timeout(book, monkeypatch, tmp_path, task):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    seen = []

    def call(messages, model, key, **kw):
        seen.append(kw)
        return json.dumps(REPLIES[task])

    out = grok.run_task(book, task, out_path=str(tmp_path / f"{task}.md"), model="grok-test", call=call)
    assert Path(out).is_file()
    assert seen, "expected at least one Grok call"
    assert all(s.get("stream") is True for s in seen)
    assert all(s.get("timeout") == 600 for s in seen)


def test_draft_timeout_follows_xai_timeout(book, monkeypatch, tmp_path):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    monkeypatch.setenv("XAI_TIMEOUT", "900")
    seen = []

    def call(messages, model, key, **kw):
        seen.append(kw)
        return json.dumps(REPLIES["blurb"])

    grok.run_task(book, "blurb", out_path=str(tmp_path / "b.md"), call=call)
    assert seen and seen[0]["stream"] is True and seen[0]["timeout"] == 900


def test_draft_uses_saved_summaries_message(book, monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    from seriousbooks_toolkit import review
    from seriousbooks_toolkit.convert import load_chapters
    chs = load_chapters(book.chapters_dir, book.scene_break)
    for c in chs:
        review.save_cached_digest(book, c, "grok-test", {"events": [{"when": "night", "what": "lamp out"}],
                                                         "facts": [], "open_threads": []})
    seen = []

    def call(messages, model, key, **kw):
        seen.append({"kw": kw, "prompt": messages[1]["content"]})
        return json.dumps(REPLIES["bible"])

    grok.run_task(book, "bible", out_path=str(tmp_path / "bible.md"), model="grok-test", call=call)
    out = capsys.readouterr().out
    assert "Using saved summaries for 3 of 3 chapters" in out
    assert "Writing the series bible, step 1 of 1" in out
    assert "Wrote " in out
    assert all(s["kw"].get("stream") is True and s["kw"].get("timeout") == 600 for s in seen)
    assert any("CHAPTER SUMMARIES:" in s["prompt"] or s["prompt"].startswith("Chapter ") for s in seen)


def test_draft_retries_timeout_then_succeeds(book, monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    calls = {"n": 0}

    def call(messages, model, key, **kw):
        calls["n"] += 1
        assert kw.get("stream") is True and kw.get("timeout") == 600
        if calls["n"] == 1:
            raise grok.GrokTimeout("nope", waited=600)
        return json.dumps(REPLIES["blurb"])

    grok.run_task(book, "blurb", out_path=str(tmp_path / "b.md"), call=call)
    assert calls["n"] == 2
    assert "trying once more" in capsys.readouterr().out


def test_draft_timeout_twice_is_friendly(book, monkeypatch, tmp_path):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")

    def call(messages, model, key, **kw):
        raise grok.GrokTimeout("nope", waited=600)

    with pytest.raises(grok.GrokError, match="Grok took longer than 600 seconds on the series bible"):
        grok.run_task(book, "bible", out_path=str(tmp_path / "b.md"), call=call)


def test_large_bible_batches_from_cached_summaries(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    (tmp_path / "book.yaml").write_text("title: Long Watch\nauthor: Sam Example\nchapters: chapters\n", encoding="utf-8")
    ch = tmp_path / "chapters"
    ch.mkdir()
    for i in range(1, 14):
        (ch / f"{i:02d}.md").write_text(f"# Watch {i}\n\nAn invented night watch on the dock.\n", encoding="utf-8")
    from seriousbooks_toolkit import review
    from seriousbooks_toolkit.config import load_config
    from seriousbooks_toolkit.convert import load_chapters
    book = load_config(tmp_path / "book.yaml", use_profile=False)
    for c in load_chapters(book.chapters_dir, book.scene_break):
        review.save_cached_digest(book, c, "grok-test", {"events": [], "facts": [], "open_threads": []})
    seen = []

    def call(messages, model, key, **kw):
        seen.append(kw)
        return json.dumps(REPLIES["bible"])

    grok.run_task(book, "bible", out_path=str(tmp_path / "bible.md"), model="grok-test", call=call)
    out = capsys.readouterr().out
    assert "Using saved summaries for 13 of 13 chapters" in out
    assert "Writing the series bible, step 2 of 3" in out
    assert "Writing the series bible, step 3 of 3" in out
    # 2 batches + 1 merge
    assert len(seen) == 3
    assert all(s.get("stream") is True and s.get("timeout") == 600 for s in seen)
