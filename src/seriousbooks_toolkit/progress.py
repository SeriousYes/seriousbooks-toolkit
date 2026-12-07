"""Structured job progress for the GUI. Safe to call from the CLI (no-ops when no job is bound)."""
from __future__ import annotations

import contextvars
import threading
import time
from contextlib import contextmanager
from typing import Any

# Rough reply sizes (characters), used to fill a bar while a streamed call is running.
# Capped at 95% until the item is marked done. From observed Grok reviews/drafts.
EXPECTED_CHARS = {
    "review-digest": 4000,
    "review-continuity": 6000,
    "review-merge": 16000,
    "listing": 2500,
    "blurb": 2000,
    "synopsis": 8000,
    "bible": 25000,
    "bible-merge": 40000,
    "cover generate": 500,
}

STATES = ("waiting", "running", "done", "skipped", "failed")

monotonic = time.monotonic
_active_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("progress_item", default=None)
_lock = threading.Lock()
_current: JobProgress | None = None


def expected(task: str | None) -> int:
    return EXPECTED_CHARS.get(task or "", 4000)


class JobProgress:
    def __init__(self, clock=None) -> None:
        self.clock = clock or monotonic
        self.t0 = self.clock()
        self._lock = threading.Lock()
        self.phase = ""
        self.items: list[dict[str, Any]] = []

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            items = [dict(it) for it in self.items]
        now = self.clock()
        done_n = 0
        frac = 0.0
        for it in items:
            started = it.get("started")
            if it["state"] == "running" and started is not None:
                it["elapsed"] = round(max(0.0, now - float(started)), 1)
            elif "elapsed" not in it:
                it["elapsed"] = 0
            # Don't leak the monotonic start time to the client.
            it.pop("started", None)
            if it["state"] in {"done", "skipped", "failed"}:
                done_n += 1
                frac += 1.0
            elif it["state"] == "running":
                exp = int(it.get("expected") or 0)
                chars = int(it.get("chars") or 0)
                if exp > 0 and chars > 0:
                    frac += min(0.95, chars / exp)
                else:
                    frac += 0.05
        total = len(items)
        percent = 100 if total and done_n == total else (int(100 * frac / total) if total else 0)
        if total and done_n == total:
            percent = 100
        elif percent >= 100:
            percent = 95
        return {
            "phase": self.phase,
            "done": done_n,
            "total": total,
            "percent": percent,
            "elapsed": round(max(0.0, now - self.t0), 1),
            "items": items,
        }

    def set_phase(self, phase: str, items: list[dict[str, Any]] | None = None) -> None:
        with self._lock:
            self.phase = phase or ""
            if items is not None:
                self.items = [_normalize_item(it) for it in items]

    def set_state(self, item_id: str, state: str, **extra: Any) -> None:
        with self._lock:
            it = self._find(item_id)
            if it is None:
                it = _normalize_item({"id": item_id, "label": extra.get("label") or item_id, "state": state})
                self.items.append(it)
            self._apply(it, state, extra)

    def set_chars(self, item_id: str, chars: int) -> None:
        with self._lock:
            it = self._find(item_id)
            if it is None:
                return
            it["chars"] = int(chars)
            if it["state"] == "waiting":
                it["state"] = "running"
                it["started"] = self.clock()

    def finish_remaining(self, state: str = "done") -> None:
        with self._lock:
            now = self.clock()
            for it in self.items:
                if it["state"] in {"waiting", "running"}:
                    if it["state"] == "running" and it.get("started") is not None:
                        it["elapsed"] = round(max(0.0, now - float(it["started"])), 1)
                    it["state"] = state

    def _find(self, item_id: str) -> dict[str, Any] | None:
        for it in self.items:
            if it["id"] == item_id:
                return it
        return None

    def _apply(self, it: dict[str, Any], state: str, extra: dict[str, Any]) -> None:
        prev = it["state"]
        if state in STATES:
            it["state"] = state
        if state == "running" and prev != "running":
            it["started"] = self.clock()
        if state in {"done", "skipped", "failed"} and it.get("started") is not None:
            it["elapsed"] = round(max(0.0, self.clock() - float(it["started"])), 1)
        for k in ("label", "kind", "chars", "expected"):
            if k in extra and extra[k] is not None:
                it[k] = extra[k]


def _normalize_item(raw: dict[str, Any]) -> dict[str, Any]:
    state = raw.get("state") if raw.get("state") in STATES else "waiting"
    it: dict[str, Any] = {
        "id": str(raw.get("id") or raw.get("label") or "item"),
        "label": str(raw.get("label") or raw.get("id") or "item"),
        "kind": str(raw.get("kind") or "step"),
        "state": state,
        "chars": int(raw.get("chars") or 0),
        "expected": int(raw.get("expected") or 0),
        "elapsed": float(raw.get("elapsed") or 0),
    }
    if state == "running" and raw.get("started") is None:
        it["started"] = monotonic()
    elif raw.get("started") is not None:
        it["started"] = raw["started"]
    return it


def bind(prog: JobProgress | None) -> None:
    global _current
    with _lock:
        _current = prog


def unbind(prog: JobProgress | None = None) -> None:
    global _current
    with _lock:
        if prog is None or _current is prog:
            _current = None


def current() -> JobProgress | None:
    with _lock:
        return _current


def snapshot() -> dict[str, Any] | None:
    p = current()
    return p.snapshot() if p else None


def set_phase(phase: str, items: list[dict[str, Any]] | None = None) -> None:
    p = current()
    if p:
        p.set_phase(phase, items)


def set_state(item_id: str, state: str, **extra: Any) -> None:
    p = current()
    if p:
        p.set_state(item_id, state, **extra)


def note_chars(n: int) -> None:
    p = current()
    item_id = _active_id.get()
    if p and item_id:
        p.set_chars(item_id, int(n))


@contextmanager
def track(item_id: str, *, expected: int | None = None, label: str | None = None, kind: str | None = None):
    """Mark an item running for the duration of a Grok call (thread-safe / concurrent)."""
    set_state(item_id, "running", expected=expected, label=label, kind=kind)
    token = _active_id.set(item_id)
    try:
        yield
    except Exception:
        p = current()
        if p:
            it_state = None
            snap = p.snapshot()
            for it in snap["items"]:
                if it["id"] == item_id:
                    it_state = it["state"]
                    break
            if it_state == "running":
                set_state(item_id, "failed")
        raise
    finally:
        _active_id.reset(token)
        # Leave state as-is if the caller already set done/skipped/failed.
        p = current()
        if p:
            snap = p.snapshot()
            for it in snap["items"]:
                if it["id"] == item_id and it["state"] == "running":
                    set_state(item_id, "done")
                    break
