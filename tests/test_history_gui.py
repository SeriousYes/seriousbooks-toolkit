"""History page: structured history and diff data for the GUI (no raw Markdown dumped into the log)."""
import json
import re
from pathlib import Path

from seriousbooks_toolkit import revisions as rv
from seriousbooks_toolkit.config import load_config


def _book(tmp_path):
    (tmp_path / "chapters").mkdir()
    (tmp_path / "chapters" / "01.md").write_text("# One\n\nThe tired keeper lit the lamp.\n", encoding="utf-8")
    (tmp_path / "book.yaml").write_text("title: History Book\nauthor: Ann Invented\nprofile: false\n", encoding="utf-8")
    b = load_config(tmp_path / "book.yaml", use_profile=False)
    rv.snapshot(b, "first")
    (tmp_path / "chapters" / "01.md").write_text("# One\n\nThe weary keeper lit the lamp and smiled.\n", encoding="utf-8")
    (tmp_path / "chapters" / "02.md").write_text("# Two\n\nExtra chapter text.\n", encoding="utf-8")
    rv.snapshot(b, "second")
    return b


def test_history_rows_newest_first_with_change(tmp_path):
    b = _book(tmp_path)
    rows = rv.history_rows(b)
    assert [r["rev"] for r in rows] == ["r2", "r1"]
    assert rows[1]["change"] == rows[1]["words"] > 0
    assert rows[0]["words"] - rows[1]["words"] == rows[0]["change"] > 0
    assert rows[0]["message"] == "second"


def test_diff_data_has_files_and_segments(tmp_path):
    b = _book(tmp_path)
    d = rv.diff_data(b, "r1", "r2")
    assert d["title"] == "r1 to r2"
    names = {f["file"]: f for f in d["files"]}
    assert any(n.endswith("02.md") and f["status"] == "added" for n, f in names.items())
    one = next(f for n, f in names.items() if n.endswith("01.md"))
    kinds = [s["kind"] for s in one["segments"]]
    assert "del" in kinds and "add" in kinds
    assert any("tired" in s["text"] for s in one["segments"] if s["kind"] == "del")
    assert any("weary" in s["text"] for s in one["segments"] if s["kind"] == "add")
    # the Markdown report still works for the command line
    md = rv.diff_report(b, "r1", "r2")
    assert "~~tired" in md and "**weary" in md


def test_history_and_diff_endpoints(tmp_path):
    from tests.test_modules import _gui
    b = _book(tmp_path)
    httpd, base, token, call = _gui(b.base)
    try:
        path = str(b.base)
        code, body = call("/api/history?path=" + path)
        assert code == 200 and [r["rev"] for r in json.loads(body)["rows"]] == ["r2", "r1"]
        code, body = call("/api/diff?path=" + path + "&a=r1&b=r2")
        assert code == 200 and json.loads(body)["files"]
    finally:
        httpd.shutdown()


def test_history_page_renders_tables_not_log():
    js = (Path(__file__).resolve().parents[1] / "src" / "seriousbooks_toolkit" / "gui.js").read_text(encoding="utf-8")
    hist = js[js.index("  async history(m) {"):js.index("  async serial(m) {")]
    assert 'runAct("history")' not in hist and 'runAct("diff"' not in hist
    assert "/api/history?path=" in hist and "/api/diff?path=" in hist
    assert "hist-table" in hist
    assert "mdToHtml(await r.text())" in js      # serial schedule preview is rendered, not raw Markdown
