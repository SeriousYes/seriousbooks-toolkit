"""Word-count goals and streaks.

The toolkit notes the book's word count now and then: when the app opens the Dashboard, when a build finishes and when a
chapter is saved in the editor. Each note (a snapshot) is a day and the total words of the book's chapters. The words
written on a day are how much the total grew that day: it is measured against the last snapshot of the day before, so
nothing is lost between days. Deleting text lowers the total; a day can only be as low as zero new words.

Snapshots are kept in ``wordlog.json`` next to ``book.yaml`` (plain JSON, one line per snapshot). The goals live under
``word_goals:`` in ``book.yaml`` (``daily:`` and ``weekly:``), or once for every book in the master folder's
``defaults.yaml``. A week starts on Monday.
"""
from __future__ import annotations

import datetime
import json
from pathlib import Path

from .config import Book, ConfigError

LOG_FILE = "wordlog.json"
DEFAULTS = {"daily": 0, "weekly": 0}
KEEP_DAYS = 400


def _today(today: str | datetime.date | None = None) -> datetime.date:
    if today is None:
        return datetime.date.today()
    return today if isinstance(today, datetime.date) else datetime.date.fromisoformat(str(today))


def goals_for(book: Book) -> dict:
    raw = (book.data or {}).get("word_goals") or {}
    if isinstance(raw, (int, str)) and not isinstance(raw, bool):
        raw = {"daily": raw}
    if not isinstance(raw, dict):
        raise ConfigError("word_goals: must be a mapping, for example word_goals: {daily: 1000, weekly: 5000}")
    out = dict(DEFAULTS)
    for k, v in raw.items():
        if k not in DEFAULTS:
            raise ConfigError(f"word_goals.{k} is not a setting. Use daily and weekly.")
        try:
            n = int(str(v).replace(",", "").strip() or 0)
        except ValueError as e:
            raise ConfigError(f"word_goals.{k} must be a whole number of words, got {v!r}") from e
        if n < 0:
            raise ConfigError(f"word_goals.{k} cannot be negative")
        out[k] = n
    return out


# ---------------- the log ----------------

def _path(book: Book) -> Path:
    return book.base / LOG_FILE


def read_log(book: Book) -> list[dict]:
    p = _path(book)
    if not p.is_file():
        return []
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    snaps = d.get("snapshots") if isinstance(d, dict) else d
    out = []
    for s in snaps or []:
        try:
            out.append({"at": str(s["at"]), "total": int(s["total"]), "why": str(s.get("why") or "")})
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _write_log(book: Book, snaps: list[dict]) -> None:
    p = _path(book)
    p.write_text(json.dumps({"note": "Word count snapshots for the writing goals (SeriousBooks Toolkit).", "snapshots": snaps}, indent=None) + "\n",
                 encoding="utf-8")


def _revision_points(book: Book) -> list[dict]:
    try:
        from . import revisions as rv
        return [{"at": r["time"], "total": int(r["total_words"]), "why": "revision"} for r in rv.revisions(book) if "total_words" in r and "time" in r]
    except Exception:  # noqa: BLE001
        return []


def snapshot(book: Book, why: str = "app", today: str | datetime.date | None = None) -> bool:
    """Note the current word count. Returns True when a snapshot was written (unchanged counts on the same day are not repeated)."""
    try:
        from .wordcount import book_words
        total = book_words(book)[0]
    except Exception:  # noqa: BLE001
        return False
    now = datetime.datetime.now() if today is None else datetime.datetime.combine(_today(today), datetime.time(12, 0))
    snaps = read_log(book)
    if snaps:
        last = snaps[-1]
        if last["total"] == total and last["at"][:10] == now.date().isoformat():
            return False
    snaps.append({"at": now.isoformat(timespec="seconds"), "total": total, "why": why})
    cutoff = (now.date() - datetime.timedelta(days=KEEP_DAYS)).isoformat()
    old = [s for s in snaps if s["at"][:10] < cutoff]
    new = [s for s in snaps if s["at"][:10] >= cutoff]
    if old:                       # keep one (the last) snapshot from before the cut-off, as the starting point
        new.insert(0, old[-1])
    _write_log(book, new)
    return True


# ---------------- words per day ----------------

def daily_counts(book: Book) -> dict[str, int]:
    """{date: new words} for every day that has a snapshot (negative days are 0)."""
    pts = sorted(read_log(book) + _revision_points(book), key=lambda s: s["at"])
    end_of_day: dict[str, int] = {}
    for s in pts:
        end_of_day[s["at"][:10]] = s["total"]
    days = sorted(end_of_day)
    out = {}
    for i, d in enumerate(days):
        before = end_of_day[days[i - 1]] if i else 0
        out[d] = max(0, end_of_day[d] - before) if i else 0     # the very first snapshot is the starting point
    return out


def _week_start(d: datetime.date) -> datetime.date:
    return d - datetime.timedelta(days=d.weekday())


def summary(book: Book, today: str | datetime.date | None = None, days_back: int = 28) -> dict:
    t = _today(today)
    goals = goals_for(book)
    counts = daily_counts(book)
    today_words = counts.get(t.isoformat(), 0)
    ws = _week_start(t)
    week_words = sum(v for k, v in counts.items() if ws.isoformat() <= k <= t.isoformat())

    def met(d: datetime.date) -> bool:
        return goals["daily"] > 0 and counts.get(d.isoformat(), 0) >= goals["daily"]

    # streak: consecutive days with the daily goal met, ending today (or yesterday, if today is not done yet)
    streak = 0
    d = t if met(t) else t - datetime.timedelta(days=1)
    while met(d) and (t - d).days < 3650:
        streak += 1
        d -= datetime.timedelta(days=1)
    best, run, prev = 0, 0, None
    for k in sorted(counts):
        dd = datetime.date.fromisoformat(k)
        if goals["daily"] and counts[k] >= goals["daily"]:
            run = run + 1 if prev is not None and (dd - prev).days == 1 else 1
            best = max(best, run)
            prev = dd
        else:
            run, prev = 0, None

    chart = []
    for i in range(days_back - 1, -1, -1):
        dd = t - datetime.timedelta(days=i)
        chart.append({"date": dd.isoformat(), "words": counts.get(dd.isoformat(), 0), "met": met(dd)})
    weeks = []
    for i in range(7, -1, -1):
        w = ws - datetime.timedelta(weeks=i)
        e = w + datetime.timedelta(days=6)
        weeks.append({"start": w.isoformat(), "words": sum(v for k, v in counts.items() if w.isoformat() <= k <= e.isoformat())})
    from .wordcount import book_words
    try:
        total = book_words(book)[0]
    except Exception:  # noqa: BLE001
        total = 0
    return {"goals": goals, "today": t.isoformat(), "today_words": today_words, "week_start": ws.isoformat(), "week_words": week_words,
            "streak": streak, "best_streak": best, "chart": chart, "weeks": weeks, "total_words": total, "snapshots": len(read_log(book)),
            "tracking_since": min(counts) if counts else ""}
