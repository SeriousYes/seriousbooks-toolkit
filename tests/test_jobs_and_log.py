"""Live Grok job progress, error surfacing, pythonw stdout=None, and the diagnostic log (v0.13.2)."""
from __future__ import annotations

import json
import sys
import threading
import time
import urllib.error

import pytest

from conftest import wait_gui_job
from seriousbooks_toolkit import diaglog, grok, gui, review
from seriousbooks_toolkit.cli import main
from seriousbooks_toolkit.config import load_config
from tests.test_modules import _gui


def _digest_and_final(messages, model, key, **kw):
    content = messages[1]["content"]
    if content.startswith("Chapter"):
        return json.dumps({"events": [{"when": "night", "what": "lamp out"}], "facts": [], "open_threads": []})
    return json.dumps({"timeline": [{"chapters": [1], "issue": "A timing slip", "suggestion": "Add a night"}],
                       "plot": []})


def test_review_grok_progress_and_order(book, monkeypatch, capsys):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    seen = []

    def fake(messages, model, key, **kw):
        seen.append(messages[1]["content"])
        return _digest_and_final(messages, model, key, **kw)

    text, notes = review.run_review(book, {"timeline", "plot"}, call=fake)
    out = capsys.readouterr().out
    assert "Reading chapter 1 of 3:" in out
    assert "Reading chapter 2 of 3:" in out
    assert "Reading chapter 3 of 3:" in out
    assert "Checking continuity..." in out
    assert "A timing slip" in text and notes == []
    # 3 digests + 1 continuity check, result order preserved (chapter 1 then 2 then 3 in the final prompt)
    assert len(seen) == 4
    final = seen[-1]
    assert final.index("Chapter 1") < final.index("Chapter 2") < final.index("Chapter 3")


def test_review_grok_http_error_is_plain_english(book, monkeypatch, capsys):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")

    def boom(*a, **k):
        raise grok.GrokError(grok.explain_error(
            urllib.error.HTTPError("https://api.x.ai/v1/chat/completions", 401, "no", hdrs=None, fp=None)))

    text, notes = review.run_review(book, {"timeline"}, call=boom)
    assert "Grok checks skipped" in text
    assert any("rejected the key" in n or "401" in n or "XAI_API_KEY" in n for n in notes + [text])


def test_review_no_key_ends_quickly(book):
    t0 = time.monotonic()
    text, notes = review.run_review(book, {"timeline", "plot"})
    assert time.monotonic() - t0 < 2
    assert "Grok checks skipped" in text and "XAI_API_KEY is not set" in text
    assert notes


def test_cli_review_grok_progress_and_wrote(proj, monkeypatch, capsys):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    monkeypatch.setattr(grok, "call_api", _digest_and_final)
    assert main(["review", str(proj), "--grok", "--skip", "repeats,phrases,aiisms"]) == 0
    captured = capsys.readouterr()
    out = captured.out + captured.err
    assert "Reading chapter 1 of 3:" in out
    assert "Checking continuity..." in out
    assert "wrote" in out and "review-report.md" in out


def test_run_cli_pythonw_stdout_none(proj, monkeypatch):
    """pythonw leaves sys.stdout/stderr as None; jobs must still capture progress and finish."""
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    monkeypatch.setattr(grok, "call_api", _digest_and_final)
    old = sys.stdout, sys.stderr, sys.stdin
    try:
        sys.stdout = sys.stderr = sys.stdin = None
        r = gui.run_cli(["review", str(proj), "--grok", "--skip", "repeats,phrases,aiisms"])
    finally:
        sys.stdout, sys.stderr, sys.stdin = old
    assert r["code"] == 0
    assert "Reading chapter 1 of 3:" in r["log"]
    assert "Checking continuity..." in r["log"]
    assert "wrote" in r["log"]


def test_start_job_streams_progress_live(proj, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    gate = threading.Event()
    started = threading.Event()
    calls = {"n": 0}

    def fake(messages, model, key, **kw):
        calls["n"] += 1
        if messages[1]["content"].startswith("Chapter") and calls["n"] == 1:
            started.set()
            assert gate.wait(5), "test gate was not released"
        return _digest_and_final(messages, model, key, **kw)

    monkeypatch.setattr(grok, "call_api", fake)
    job_id = gui.start_cli_job(["review", str(proj), "--grok", "--skip", "repeats,phrases,aiisms"],
                               files_root=proj)
    assert started.wait(5)
    snap = gui.job_snapshot(job_id)
    assert snap and not snap["done"]
    assert "Reading chapter" in (snap["log"] or "")
    gate.set()
    done = gui.wait_job(job_id, timeout=30)
    assert done["done"] and done["code"] == 0
    assert "Checking continuity..." in done["log"] and "wrote" in done["log"]


def test_worker_exception_surfaces_and_ends(proj, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")

    def boom(*a, **k):
        raise RuntimeError("simulated worker crash")

    monkeypatch.setattr(grok, "call_api", boom)
    r = gui.run_cli(["review", str(proj), "--grok", "--skip", "repeats,phrases,aiisms"])
    assert r["code"] != 0 or "skipped" in r["log"].lower() or "wrong" in r["log"].lower() or "crash" in r["log"].lower()
    # run_review catches non-GrokError? it only catches GrokError, so this should surface
    assert "simulated worker crash" in r["log"] or "Something went wrong" in r["log"]
    # and the job must have ended (run_cli returns)
    assert r["log"]


def test_timeout_error_is_plain_english():
    msg = grok.explain_error(TimeoutError("timed out"))
    assert "didn't respond in time" in msg and "120" in msg
    assert "internet" not in msg.lower()
    long = grok.explain_error(TimeoutError("timed out"), timeout=600)
    assert "600" in long and "internet" not in long.lower()
    conn = grok.explain_error(urllib.error.URLError("Network unreachable"))
    assert "internet" in conn.lower() and "Could not reach" in conn


def test_gui_run_review_via_http(proj, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    monkeypatch.setattr(grok, "call_api", _digest_and_final)
    httpd, base, token, call = _gui(proj)
    try:
        code, r = wait_gui_job(call, "/api/run", {"path": str(proj), "action": "review", "options": {"grok": 1}})
        assert code == 200 and r["done"] and r["code"] == 0
        assert "Reading chapter 1 of 3:" in r["log"]
        assert "Checking continuity..." in r["log"]
        assert "wrote" in r["log"]
    finally:
        httpd.shutdown()


def test_log_redacts_api_key(tmp_path, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "sk-secret-should-never-appear")
    diaglog.reset()
    diaglog.info("user set XAI_API_KEY=sk-secret-should-never-appear and Authorization: Bearer sk-secret-should-never-appear")
    diaglog.info("plain bearer sk-secret-should-never-appear in a header")
    text = diaglog.log_path().read_text(encoding="utf-8")
    assert "sk-secret-should-never-appear" not in text
    assert "[redacted]" in text


def test_log_records_cli_and_never_prompt_text(proj, monkeypatch, capsys):
    monkeypatch.setenv("XAI_API_KEY", "sk-secret-should-never-appear")
    # A fake that would have included manuscript text if we wrongly logged the request body
    def fake(messages, model, key, **kw):
        assert "sk-secret-should-never-appear"  # the key is in the env, not our concern here
        return _digest_and_final(messages, model, key, **kw)
    monkeypatch.setattr(grok, "call_api", fake)
    assert main(["review", str(proj), "--grok", "--skip", "repeats,phrases,aiisms"]) == 0
    capsys.readouterr()
    # force handlers to flush
    diaglog.setup().handlers[0].flush()
    text = diaglog.log_path().read_text(encoding="utf-8")
    assert "cli: review" in text
    assert "job start:" in text or "cli finish:" in text
    assert "sk-secret-should-never-appear" not in text
    assert "Authorization" not in text or "[redacted]" in text
    # Titles may appear in progress lines; manuscript body must not.
    assert "halfway up the stairs with a mug of tea" not in text
    assert "That's a decision." not in text


def test_log_grok_call_shape_not_key_or_prompt(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "sk-secret-should-never-appear")
    diaglog.reset()

    class R:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self):
            return json.dumps({"choices": [{"message": {"content": '{"ok": true}'}}]}).encode()
        def __iter__(self):
            return iter(())

    def fake_open(req, timeout=0, retries=0):
        # The request body contains the prompt; the log must not.
        return R()

    monkeypatch.setattr(grok, "_urlopen", fake_open)
    grok.call_api([{"role": "user", "content": "CHAPTER TEXT THAT MUST NOT BE LOGGED"}],
                  "grok-test", "sk-secret-should-never-appear", task="review-digest")
    diaglog.setup().handlers[0].flush()
    text = diaglog.log_path().read_text(encoding="utf-8")
    assert "sk-secret-should-never-appear" not in text
    assert "CHAPTER TEXT THAT MUST NOT BE LOGGED" not in text
    assert "grok call" in text and "model=grok-test" in text and "task=review-digest" in text
    assert "http=200" in text and "duration=" in text


def test_cli_log_tail(capsys):
    diaglog.info("hello-from-test-log")
    diaglog.setup().handlers[0].flush()
    assert main(["log", "--tail", "20"]) == 0
    out = capsys.readouterr().out
    assert "hello-from-test-log" in out
    assert str(diaglog.log_path())  # path is defined
    assert main(["log", "--tail", "5"]) == 0


def test_gui_log_endpoints(proj):
    diaglog.info("gui-log-endpoint-probe")
    diaglog.setup().handlers[0].flush()
    httpd, base, token, call = _gui(proj)
    try:
        assert call("/api/log?tail=50", tok="wrong")[0] == 403
        code, body = call("/api/log?tail=50")
        assert code == 200
        data = json.loads(body)
        assert "gui-log-endpoint-probe" in data["text"]
        assert data["path"].endswith("seriousbooks.log")
        # open may fail in this environment (no xdg-open display); must still return the path
        code, body = call("/api/log", {"action": "open"})
        assert code == 200
        opened = json.loads(body)
        assert opened["path"].endswith("seriousbooks.log")
    finally:
        httpd.shutdown()


def test_safe_print_with_stdout_none():
    old = sys.stdout, sys.stderr
    try:
        sys.stdout = sys.stderr = None
        grok.safe_print("this must not raise")
    finally:
        sys.stdout, sys.stderr = old
