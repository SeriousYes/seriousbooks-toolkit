"""Word-count goals and streaks."""
import json

import pytest
import yaml

from seriousbooks_toolkit import goals as gl
from seriousbooks_toolkit.config import ConfigError, load_config


@pytest.fixture
def book(proj):
    (proj / gl.LOG_FILE).unlink(missing_ok=True)
    return load_config(proj / "book.yaml")


def log(book, points):
    (book.base / gl.LOG_FILE).write_text(json.dumps({"snapshots": [{"at": a + "T12:00:00", "total": t, "why": "test"} for a, t in points]}))


def set_goals(book, **g):
    raw = yaml.safe_load((book.base / "book.yaml").read_text())
    raw["word_goals"] = g
    (book.base / "book.yaml").write_text(yaml.safe_dump(raw))
    return load_config(book.base / "book.yaml")


def test_words_per_day_and_first_snapshot_is_starting_point(book):
    log(book, [("2026-11-30", 1000), ("2026-12-01", 1500), ("2026-12-02", 1400), ("2026-12-02", 1900), ("2026-12-04", 2200)])
    d = gl.daily_counts(book)
    assert d == {"2026-11-30": 0, "2026-12-01": 500, "2026-12-02": 400, "2026-12-04": 300}   # deletions never make a day negative


def test_streak_today_and_yesterday_grace(book):
    b = set_goals(book, daily=400, weekly=1500)
    log(b, [("2026-11-30", 0), ("2026-12-01", 500), ("2026-12-02", 950), ("2026-12-03", 1400), ("2026-12-04", 1500)])
    s = gl.summary(b, today="2026-12-04")
    assert s["streak"] == 3            # 1st, 2nd, 3rd met it; today (100) has not yet, so the streak still counts up to yesterday
    assert s["today_words"] == 100 and s["week_words"] == 1500 and s["week_start"] == "2026-11-30"
    s = gl.summary(b, today="2026-12-03")
    assert s["streak"] == 3 and s["best_streak"] == 3
    s = gl.summary(b, today="2026-12-05")           # a whole day with nothing written breaks it
    assert s["streak"] == 0


def test_master_default_and_bad_values(book):
    from seriousbooks_toolkit import settings_master as sm
    from seriousbooks_toolkit.gui import master_dir_for
    master_dir_for("")
    raw = yaml.safe_load((book.base / "book.yaml").read_text())
    raw.pop("word_goals")
    (book.base / "book.yaml").write_text(yaml.safe_dump(raw))
    book = load_config(book.base / "book.yaml")
    sm.save_default(book, "word_goals.daily", 800)
    b = load_config(book.base / "book.yaml")
    assert gl.goals_for(b)["daily"] == 800
    b2 = set_goals(b, daily=300)
    assert gl.goals_for(b2)["daily"] == 300
    for bad in ({"daily": "many"}, {"weekly": -1}, {"monthly": 5}):
        with pytest.raises(ConfigError):
            gl.goals_for(type("B", (), {"data": {"word_goals": bad}})())


def test_snapshot_skips_unchanged_and_records_change(book):
    assert gl.snapshot(book, "test", today="2026-12-01") is True
    assert gl.snapshot(book, "test", today="2026-12-01") is False
    ch = sorted((book.base / "chapters").glob("*.md"))[0]
    ch.write_text(ch.read_text(encoding="utf-8") + "\n\nOne more short paragraph was written here today.\n", encoding="utf-8")
    assert gl.snapshot(book, "test", today="2026-12-02") is True
    d = gl.daily_counts(book)
    assert d["2026-12-02"] >= 8


def test_cli_and_endpoint(book, capsys):
    from seriousbooks_toolkit.cli import main
    assert main(["goals", str(book.base), "--daily", "1000", "--weekly", "5000"]) == 0
    out = capsys.readouterr().out
    assert "Today" in out and "1,000 goal" in out and "Streak" in out
    from tests.test_modules import _gui
    httpd, base, token, call = _gui(book.base)
    try:
        path = str(book.base)
        d = json.loads(call("/api/goals?path=" + path)[1])
        assert d["goals"]["daily"] == 1000 and len(d["chart"]) == 28 and "word_goals.daily" in d["master"]["keys"]
        d = json.loads(call("/api/goals", {"path": path, "action": "set", "daily": "750", "weekly": ""})[1])
        assert d["goals"]["daily"] == 750 and d["goals"]["weekly"] == 0
        assert call("/api/goals", {"path": path, "action": "set", "daily": "x"})[0] == 400
        assert call("/api/goals", {"path": path, "action": "save_default", "daily": "900"})[0] == 200
        assert call("/api/goals", {"path": path, "action": "nope"})[0] == 400
        assert call("/api/status?path=" + path)[0] == 200           # opening the Dashboard notes the word count
    finally:
        httpd.shutdown()
