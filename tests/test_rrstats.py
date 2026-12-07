"""Royal Road stats log: typed or pasted numbers, changes since the last entry, CSV in and out."""
import json

import pytest

from seriousbooks_toolkit import rrstats as rs
from seriousbooks_toolkit.config import ConfigError, load_config


@pytest.fixture
def book(proj):
    (proj / rs.STATS_FILE).unlink(missing_ok=True)
    return load_config(proj / "book.yaml")


def test_add_update_and_summary(book):
    rs.add(book, "2026-11-01", {"views": "1,200", "followers": 40, "score": "4.4"})
    rs.add(book, "2026-11-15", {"views": "2.5k", "followers": "55", "favorites": 10}, "after ch 5")
    rs.add(book, "2026-11-15", {"ratings": 7})                      # same date: fills in, keeps the rest
    rows = rs.load(book)
    assert [r["date"] for r in rows] == ["2026-11-01", "2026-11-15"]
    assert rows[1]["views"] == 2500 and rows[1]["ratings"] == 7 and rows[1]["followers"] == 55 and rows[1]["note"] == "after ch 5"
    s = rs.summary(book)
    ch = s["changes"]["views"]
    assert ch["delta"] == 1300 and ch["days"] == 14 and ch["since"] == "2026-11-01" and ch["percent"] == 108.3
    assert s["changes"]["favorites"] is None            # only one point
    assert s["latest"]["date"] == "2026-11-15" and len(s["series"]["views"]) == 2


def test_bad_input_refused(book):
    for date, vals in (("", {"views": 1}), ("yesterday", {"views": 1}), ("2026-11-01", {}), ("2026-11-01", {"views": "lots"}),
                       ("2026-11-01", {"views": -5}), ("2026-11-01", {"score": 9})):
        with pytest.raises(ConfigError):
            rs.add(book, date, vals)
    assert not (book.base / rs.STATS_FILE).exists()


def test_date_formats():
    assert rs.parse_date("12/07/2026") == "2026-12-07" and rs.parse_date("Dec 7, 2026") == "2026-12-07" and rs.parse_date("2026/12/07") == "2026-12-07"


def test_paste_panel_text():
    text = """
    TOTAL VIEWS
    12,345
    AVERAGE VIEWS
    410
    FOLLOWERS
    231
    FAVORITES
    98
    RATINGS
    37
    PAGES
    146
    """
    assert rs.parse_pasted(text) == {"views": 12345, "average_views": 410, "followers": 231, "favorites": 98, "ratings": 37, "pages": 146}
    assert rs.parse_pasted("Total Views: 1.5k, Followers 20") == {"views": 1500, "followers": 20}
    assert rs.parse_pasted("nothing here") == {}


def test_csv_roundtrip_and_import_of_spreadsheet_headers(book, tmp_path):
    rs.add(book, "2026-11-01", {"views": 100, "followers": 5})
    p = rs.export_csv(book)
    assert p.read_text().splitlines()[0] == "date,views,average_views,followers,favorites,ratings,pages,score,note"
    other = tmp_path / "x.csv"
    other.write_text("Day,Total Views,Followers,Favourites,Notes\n11/08/2026,150,7,3,\"nice, week\"\n11/15/2026,\"1,200\",9,4,\n,,,,\n")
    assert rs.import_csv(book, other.read_text()) == 2
    rows = rs.load(book)
    assert [r["date"] for r in rows] == ["2026-11-01", "2026-11-08", "2026-11-15"]
    assert rows[1]["favorites"] == 3 and rows[1]["note"] == "nice, week" and rows[2]["views"] == 1200
    with pytest.raises(ConfigError):
        rs.import_csv(book, "foo,bar\n1,2\n")
    with pytest.raises(ConfigError):
        rs.import_csv(book, "date,notes\n2026-01-01,x\n")


def test_hand_edited_bad_line_is_skipped(book):
    (book.base / rs.STATS_FILE).write_text("date,views\n2026-11-01,100\nnot a date,5\n2026-11-02,abc\n2026-11-03,300\n")
    assert [r["date"] for r in rs.load(book)] == ["2026-11-01", "2026-11-03"]


def test_delete(book):
    rs.add(book, "2026-11-01", {"views": 1})
    rs.delete(book, "2026-11-01")
    assert rs.load(book) == []
    with pytest.raises(ConfigError):
        rs.delete(book, "2026-11-01")


def test_cli(book, capsys):
    from seriousbooks_toolkit.cli import main
    assert main(["rrstats", str(book.base), "--date", "2026-11-01", "--views", "1000", "--followers", "50"]) == 0
    assert main(["rrstats", str(book.base), "--date", "2026-11-08", "--views", "1500", "--followers", "60", "--export"]) == 0
    out = capsys.readouterr().out
    assert "+500 since 2026-11-01" in out and "Followers" in out and "royalroad-stats.csv" in out


def test_endpoint(book):
    from tests.test_modules import _gui
    httpd, base, token, call = _gui(book.base)
    try:
        path = str(book.base)
        assert json.loads(call("/api/rrstats?path=" + path)[1])["rows"] == []
        code, body = call("/api/rrstats", {"path": path, "action": "add", "date": "2026-11-01", "values": {"views": "", "followers": 5},
                                           "paste": "Total Views 900 Favorites 4", "note": "n"})
        d = json.loads(body)
        assert code == 200 and d["latest"]["views"] == 900 and d["latest"]["followers"] == 5 and d["latest"]["favorites"] == 4
        assert json.loads(call("/api/rrstats", {"path": path, "action": "parse", "paste": "Pages 12"})[1])["values"] == {"pages": 12}
        assert call("/api/rrstats", {"path": path, "action": "add", "date": "x", "values": {"views": 1}})[0] == 400
        d = json.loads(call("/api/rrstats", {"path": path, "action": "import", "text": "date,views\n2026-11-09,1000\n"})[1])
        assert d["imported"] == 1 and d["changes"]["views"]["delta"] == 100
        assert json.loads(call("/api/rrstats", {"path": path, "action": "export"})[1])["exported"] == "output/royalroad-stats.csv"
        assert len(json.loads(call("/api/rrstats", {"path": path, "action": "delete", "date": "2026-11-09"})[1])["rows"]) == 1
    finally:
        httpd.shutdown()


def test_sample_book_has_example_log(proj):
    s = rs.summary(load_config(proj / "book.yaml"))
    assert len(s["rows"]) == 5 and s["changes"]["views"]["delta"] > 0
