"""Structured job progress in /api/job snapshots and the GUI progress panel (v0.13.11)."""
from __future__ import annotations

import threading
import time

import pytest

from seriousbooks_toolkit import gui, progress as jobprog, review
from seriousbooks_toolkit.progress import JobProgress
from tests.test_review_grok import _digest_reply, _long_book


class Clock:
    def __init__(self) -> None:
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


def test_progress_snapshot_structure_and_percent_cap():
    clock = Clock()
    p = JobProgress(clock=clock)
    p.set_phase("Checking continuity", [
        {"id": "batch-1", "label": "Chapters 1-12", "kind": "batch",
         "state": "done", "chars": 9034, "expected": 6000, "elapsed": 609},
        {"id": "batch-2", "label": "Chapters 13-24", "kind": "batch",
         "state": "running", "chars": 3100, "expected": 6000},
        {"id": "batch-3", "label": "Chapters 25-33", "kind": "batch",
         "state": "waiting", "expected": 6000},
        {"id": "merge", "label": "Combining the checks", "kind": "step",
         "state": "waiting", "expected": 16000},
    ])
    snap = p.snapshot()
    assert snap["phase"] == "Checking continuity"
    assert snap["done"] == 1 and snap["total"] == 4
    # 1 done + min(0.95, 3100/6000=0.516...) + 0 + 0 = 1.516.../4 = 37%
    assert snap["percent"] == 37
    assert snap["elapsed"] == 0.0
    items = snap["items"]
    assert [it["id"] for it in items] == ["batch-1", "batch-2", "batch-3", "merge"]
    assert all("started" not in it for it in items)
    for it in items:
        assert it["state"] in {"waiting", "running", "done", "skipped", "failed"}
        assert "label" in it and "kind" in it and "chars" in it
    running = items[1]
    assert running["state"] == "running" and running["chars"] == 3100
    p.set_chars("batch-2", 20000)
    cap = p.snapshot()
    # 1 + 0.95 + 0 + 0 = 1.95/4 = 48%
    assert cap["percent"] == 48
    p.set_state("batch-2", "done")
    p.set_state("batch-3", "skipped")
    p.set_state("merge", "failed")
    done = p.snapshot()
    assert done["done"] == 4 and done["percent"] == 100
    assert [it["state"] for it in done["items"]] == ["done", "done", "skipped", "failed"]


def test_running_item_elapsed_uses_clock():
    clock = Clock()
    p = JobProgress(clock=clock)
    p.set_phase("Summarizing chapters", [
        {"id": "ch-1", "label": "Chapter 1: The Lamp", "kind": "chapter", "state": "waiting",
         "expected": 4000},
    ])
    p.set_state("ch-1", "running")
    clock.t = 125.5
    snap = p.snapshot()
    assert snap["elapsed"] == 25.5
    assert snap["items"][0]["elapsed"] == 25.5
    assert "started" not in snap["items"][0]


def _wait_done(job_id: str, timeout: float = 5) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        snap = gui.job_snapshot(job_id)
        if snap and snap["done"]:
            return snap
        time.sleep(0.05)
    pytest.fail("job did not finish")


def test_job_snapshot_includes_live_progress():
    started = threading.Event()
    gate = threading.Event()

    def fn():
        jobprog.set_phase("Checking continuity", [
            {"id": "batch-1", "label": "Chapters 1-12", "kind": "batch",
             "state": "done", "chars": 9034, "expected": 6000, "elapsed": 609},
            {"id": "batch-2", "label": "Chapters 13-24", "kind": "batch",
             "state": "running", "chars": 3100, "expected": 6000},
            {"id": "batch-3", "label": "Chapters 25-33", "kind": "batch",
             "state": "waiting", "expected": 6000},
            {"id": "merge", "label": "Combining the checks", "kind": "step",
             "state": "waiting", "expected": 16000},
        ])
        started.set()
        assert gate.wait(5)
        jobprog.set_state("batch-2", "done", chars=4000)
        jobprog.set_state("batch-3", "done")
        jobprog.set_state("merge", "done")
        return 0, None

    job_id = gui.start_job(fn, name="review")
    try:
        assert started.wait(5)
        snap = gui.job_snapshot(job_id)
        assert snap and not snap["done"]
        p = snap["progress"]
        assert p["phase"] == "Checking continuity"
        assert p["done"] == 1 and p["total"] == 4
        assert 0 < p["percent"] < 100
        assert [it["state"] for it in p["items"]] == ["done", "running", "waiting", "waiting"]
        assert p["items"][1]["chars"] == 3100
    finally:
        gate.set()
        final = _wait_done(job_id)
    assert final["code"] == 0
    assert final["progress"]["percent"] == 100
    assert all(it["state"] == "done" for it in final["progress"]["items"])


def test_review_publishes_chapter_and_batch_items(tmp_path, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    book = _long_book(tmp_path, 25)

    def fake(messages, model, key, **kw):
        return _digest_reply(messages)

    prog = JobProgress()
    jobprog.bind(prog)
    try:
        text, notes = review.run_review(book, {"timeline", "plot"}, call=fake)
    finally:
        snap = prog.snapshot()
        jobprog.unbind(prog)

    assert notes == [] and "Merged timing slip" in text
    assert snap["phase"] == "Checking continuity"
    assert snap["percent"] == 100
    ids = [it["id"] for it in snap["items"]]
    assert ids == ["batch-1", "batch-2", "batch-3", "merge"]
    assert all(it["state"] == "done" for it in snap["items"])
    assert snap["items"][0]["label"] == "Chapters 1-12"
    assert snap["items"][1]["label"] == "Chapters 13-24"
    assert snap["items"][2]["label"] == "Chapters 25-25"
    assert snap["items"][3]["label"] == "Combining the checks"


def test_review_cache_hits_mark_items_done(tmp_path, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-real")
    book = _long_book(tmp_path, 13)

    def fake(messages, model, key, **kw):
        return _digest_reply(messages)

    review.run_review(book, {"timeline", "plot"}, call=fake)
    prog = JobProgress()
    jobprog.bind(prog)
    try:
        text, notes = review.run_review(book, {"timeline", "plot"}, call=fake)
    finally:
        snap = prog.snapshot()
        jobprog.unbind(prog)

    assert notes == [] and "Merged timing slip" in text
    assert snap["phase"] == "Checking continuity"
    assert snap["percent"] == 100
    assert [it["id"] for it in snap["items"]] == ["batch-1", "batch-2", "merge"]
    assert all(it["state"] == "done" for it in snap["items"])


def test_unbound_progress_helpers_are_noops():
    jobprog.unbind()
    jobprog.set_phase("Should not exist", [{"id": "x", "label": "x"}])
    jobprog.set_state("x", "running")
    jobprog.note_chars(12)
    assert jobprog.current() is None
    assert jobprog.snapshot() is None
