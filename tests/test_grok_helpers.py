"""Grok helpers (blurb, synopsis, bible). The API is always mocked; no key is real."""
from __future__ import annotations

import json

import pytest

from seriousbooks_toolkit import grok
from seriousbooks_toolkit.cli import main

REPLIES = {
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
