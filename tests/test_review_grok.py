"""Grok draft-review: digest cache, streamed continuity, batching, accurate timeouts (v0.13.4).

The API is always mocked; no key is real and no manuscript text from a real book is used.
"""
from __future__ import annotations

import json
import time
import urllib.error

import pytest

from seriousbooks_toolkit import grok, review
from seriousbooks_toolkit.cli import main
from seriousbooks_toolkit.config import load_config
from seriousbooks_toolkit.gui import ACTIONS


def _digest_reply(messages, **kw):
    content = messages[1]["content"]
    if content.startswith("Chapter"):
        return json.dumps({"events": [{"when": "night", "what": "lamp out"}], "facts": [], "open_threads": []})
    if content.startswith("These are continuity findings"):
        return json.dumps({"timeline": [{"chapters": [1, 13], "issue": "Merged timing slip", "suggestion": "Add a night"}],
                           "plot": []})
    if "Digests of chapters" in content or content.startswith("Digests of each chapter"):
        return json.dumps({"timeline": [{"chapters": [1], "issue": "A timing slip", "suggestion": "Add a night"}],
                           "plot": []})
    return json.dumps({"timeline": [], "plot": []})


def test_digest_cache_skips_unchanged_chapters(book, monkeypatch, capsys):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    calls = []

    def fake(messages, model, key, **kw):
        calls.append(messages[1]["content"])
        return _digest_reply(messages)

    text, notes = review.run_review(book, {"timeline", "plot"}, call=fake)
    assert notes == [] and "A timing slip" in text
    assert len(calls) == 4  # 3 digests + 1 continuity
    cache = book.base / "output" / ".grok-cache"
    assert cache.is_dir() and list(cache.glob("*.json"))
    # cache files must not store chapter body text
    for p in cache.glob("*.json"):
        raw = p.read_text(encoding="utf-8")
        assert "Lamp" not in raw or "digest" in raw
        data = json.loads(raw)
        assert "digest" in data and "events" in data["digest"]
        assert book.chapters_dir.joinpath("01_the_lamp_goes_out.md").read_text() not in raw

    calls.clear()
    text2, notes2 = review.run_review(book, {"timeline", "plot"}, call=fake)
    assert notes2 == [] and "A timing slip" in text2
    assert len(calls) == 1  # only the continuity call
    assert "Digests of each chapter" in calls[0]
    out = capsys.readouterr().out
    assert "saved summary" in out
    assert "Using saved summaries for 3 of 3 chapters" in out


def test_fresh_clears_cache_and_redoes_digests(book, monkeypatch, capsys):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    calls = []

    def fake(messages, model, key, **kw):
        calls.append(messages[1]["content"])
        return _digest_reply(messages)

    review.run_review(book, {"timeline"}, call=fake)
    n_first = len(calls)
    calls.clear()
    text, notes = review.run_review(book, {"timeline"}, call=fake, fresh=True)
    assert notes == [] and "A timing slip" in text
    assert len(calls) == n_first
    assert "Ignoring saved chapter summaries" in capsys.readouterr().out
    assert any(c.startswith("Chapter") for c in calls)


def test_cli_fresh_flag(proj, monkeypatch, capsys):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    monkeypatch.setattr(grok, "call_api", lambda messages, model, key, **kw: _digest_reply(messages))
    assert main(["review", str(proj), "--grok", "--skip", "repeats,phrases,aiisms"]) == 0
    capsys.readouterr()
    assert main(["review", str(proj), "--grok", "--fresh", "--skip", "repeats,phrases,aiisms"]) == 0
    out = capsys.readouterr().out
    assert "Ignoring saved chapter summaries" in out
    assert "wrote" in out


def test_gui_review_action_passes_fresh(proj):
    argv = ACTIONS["review"](str(proj), {"grok": 1, "fresh": 1})
    assert argv[:2] == ["review", str(proj)]
    assert "--grok" in argv and "--fresh" in argv
    assert "--fresh" not in ACTIONS["review"](str(proj), {"grok": 1})


def test_api_timeout_from_env_and_book_yaml(book, monkeypatch):
    assert grok.api_timeout(book) == 600
    book.data["grok"] = {"timeout": 700}
    assert grok.api_timeout(book) == 700
    book.data["grok_timeout"] = 900
    assert grok.api_timeout(book) == 900
    monkeypatch.setenv("XAI_TIMEOUT", "480")
    assert grok.api_timeout(book) == 480
    monkeypatch.setenv("XAI_TIMEOUT", "nope")
    assert grok.api_timeout(book) == 900


def _long_book(tmp_path, n=13):
    root = tmp_path / "long-book"
    (root / "chapters").mkdir(parents=True)
    (root / "book.yaml").write_text("title: The Long Watch\nauthor: A Sample Author\n", encoding="utf-8")
    for i in range(1, n + 1):
        (root / "chapters" / f"{i:02d}-chapter.md").write_text(
            f"# Chapter {i}\n\nAn invented sample paragraph for chapter {i}. The lamp stays lit.\n",
            encoding="utf-8")
    return load_config(root / "book.yaml")


def test_long_book_is_batched_then_merged(tmp_path, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    book = _long_book(tmp_path, 13)
    tasks = []

    def fake(messages, model, key, **kw):
        tasks.append((kw.get("task"), kw.get("stream"), kw.get("timeout"), kw.get("retries")))
        return _digest_reply(messages)

    text, notes = review.run_review(book, {"timeline", "plot"}, call=fake)
    assert notes == []
    digest = [t for t in tasks if t[0] == "review-digest"]
    cont = [t for t in tasks if t[0] == "review-continuity"]
    merge = [t for t in tasks if t[0] == "review-merge"]
    assert len(digest) == 13 and len(cont) == 2 and len(merge) == 1
    assert all(t[1] is True and t[2] == 600 and t[3] == 0 for t in cont + merge)
    assert all(t[1] is not True for t in digest)
    assert "Merged timing slip" in text


def test_synthesis_timeout_message_mentions_cache_not_internet(book, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")

    def fake(messages, model, key, **kw):
        if messages[1]["content"].startswith("Chapter"):
            return _digest_reply(messages)
        raise grok.GrokTimeout(grok.explain_error(TimeoutError("timed out"), timeout=kw.get("timeout", 600)),
                               waited=kw.get("timeout", 600))

    text, notes = review.run_review(book, {"timeline", "plot"}, call=fake)
    assert "Grok checks skipped" in text
    msg = "\n".join(notes)
    assert "Grok took longer than 600 seconds on the continuity check" in msg
    assert "chapter summaries were saved" in msg
    assert "faster" in msg
    assert "internet" not in msg.lower() and "internet" not in text.lower()
    # digests were still written so a retry can skip them
    assert list((book.base / "output" / ".grok-cache").glob("*.json"))


def test_connection_error_mentions_internet():
    msg = grok.explain_error(urllib.error.URLError("Name or service not known"))
    assert "internet" in msg.lower()
    assert "didn't respond in time" not in msg


class _FakeSSE:
    def __init__(self, lines, status=200, delay=0.0):
        self._lines = [ln if isinstance(ln, (bytes, bytearray)) else (ln.encode() if ln.endswith("\n") else (ln + "\n").encode())
                       for ln in lines]
        self._i = 0
        self.status = status
        self.code = status
        self.delay = delay

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def readline(self, *a):
        if self.delay:
            time.sleep(self.delay)
        if self._i >= len(self._lines):
            return b""
        line = self._lines[self._i]
        self._i += 1
        return line

    def read(self, *a):
        rest = b"".join(self._lines[self._i:])
        self._i = len(self._lines)
        return rest


def test_call_api_streams_sse_and_prints_progress(monkeypatch, capsys):
    seen = {}
    lines = [
        'data: {"choices":[{"delta":{"content":"{\\"ok\\":"}}]}',
        "",
        'data: {"choices":[{"delta":{"reasoning":"thinking","content":""}}]}',
        'data: {"choices":[{"delta":{"content":" true}"}}]}',
        "data: [DONE]",
    ]

    def fake_open(req, timeout=0, retries=0):
        seen["body"] = json.loads(req.data.decode())
        seen["timeout"] = timeout
        seen["retries"] = retries
        return _FakeSSE(lines, delay=0.04)

    monkeypatch.setattr(grok, "_urlopen", fake_open)
    monkeypatch.setattr(grok, "PROGRESS_EVERY", 0.02)
    text = grok.call_api(
        [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}],
        "grok-test", "test-key-not-real", timeout=600, retries=0, stream=True, task="review-continuity",
    )
    assert json.loads(text) == {"ok": True}
    assert seen["body"]["stream"] is True and seen["timeout"] == 600 and seen["retries"] == 0
    out = capsys.readouterr().out
    assert "Still waiting on Grok..." in out


def test_call_api_timeout_is_grok_timeout_not_internet(monkeypatch):
    def boom(req, timeout=0, retries=0):
        raise TimeoutError("timed out")

    monkeypatch.setattr(grok, "_urlopen", boom)
    with pytest.raises(grok.GrokTimeout) as ei:
        grok.call_api([{"role": "user", "content": "hi"}], "m", "k", timeout=600, retries=0)
    assert ei.value.waited == 600
    assert "600" in str(ei.value)
    assert "internet" not in str(ei.value).lower()


def test_urlerror_timeout_reason_is_not_blamed_on_internet():
    msg = grok.explain_error(urllib.error.URLError(TimeoutError("The read operation timed out")), timeout=600)
    assert "600" in msg and "didn't respond in time" in msg
    assert "internet" not in msg.lower()


def test_one_empty_digest_is_retried_then_skipped_not_fatal(book, monkeypatch):
    """v0.13.7: a blank Grok answer for one chapter must not stop the whole review."""
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    calls = []

    def fake(messages, model, key, **kw):
        content = messages[1]["content"]
        calls.append(content[:10])
        if content.startswith("Chapter 2"):
            raise grok.GrokEmpty("Grok sent back an empty answer (finish reason: stop).")
        return _digest_reply(messages)

    text, notes = review.run_review(book, {"timeline", "plot"}, call=fake)
    assert notes == []
    assert "A timing slip" in text
    assert "Chapters Grok could not read" in text and "Chapter 2:" in text
    assert sum(1 for c in calls if c.startswith("Chapter 2")) == 2  # one retry


def test_empty_digest_then_success_on_retry(book, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    seen = {"n": 0}

    def fake(messages, model, key, **kw):
        content = messages[1]["content"]
        if content.startswith("Chapter 1") and seen["n"] == 0:
            seen["n"] += 1
            return ""
        return _digest_reply(messages)

    text, notes = review.run_review(book, {"timeline", "plot"}, call=fake)
    assert notes == [] and "could not read" not in text and "A timing slip" in text


def test_call_api_empty_content_is_grok_empty(monkeypatch):
    class R:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self, *a): return json.dumps({"choices": [{"message": {"content": ""}, "finish_reason": "stop"}]}).encode()

    monkeypatch.setattr(grok, "_urlopen", lambda req, timeout=0, retries=0: R())
    with pytest.raises(grok.GrokEmpty) as ei:
        grok.call_api([{"role": "user", "content": "hi"}], "m", "k")
    assert "finish reason: stop" in str(ei.value)


def test_safe_print_lines_never_run_together(capsys):
    import threading as th
    ts = [th.Thread(target=lambda i=i: [grok.safe_print(f"line {i}-{k}") for k in range(50)]) for i in range(4)]
    for t in ts: t.start()
    for t in ts: t.join()
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 200 and all(l.startswith("line ") and l.count("line") == 1 for l in lines)
