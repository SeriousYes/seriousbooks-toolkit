"""The codex: name finding, corrections in codex.yaml, mentions, timeline, series-bible import, CLI and GUI endpoints."""
import shutil
from pathlib import Path

import pytest
import yaml

from seriousbooks_toolkit import codex as cx
from seriousbooks_toolkit.config import ConfigError, load_config

C1 = """# One

Mira Vance walked into Fenwick Harbor at dawn. "Is the ferry running?" Mira asked. Captain Dray shook his head. The ferry was never running on a Monday.

Dray said nothing more. Mira went to the Salt Inn and slept. Then she woke, and Mira thought about Fenwick Harbor and the Lamp.

```system Status
Strength: 12
Wisdom: 9
```
"""
C2 = """# Two

Mira met Dray again in Fenwick Harbor. "We sail at dusk," Dray said. But the Salt Inn was full, and Mira Vance had no money. She looked at Dray. He said nothing.

The ferry came in. Mira smiled. Nothing else happened.
"""


@pytest.fixture
def bk(tmp_path):
    (tmp_path / "chapters").mkdir()
    (tmp_path / "chapters" / "01.md").write_text(C1, encoding="utf-8")
    (tmp_path / "chapters" / "02.md").write_text(C2, encoding="utf-8")
    (tmp_path / "book.yaml").write_text(yaml.safe_dump({"title": "Codex Book", "author": "Ann Invented", "profile": False}), encoding="utf-8")
    return load_config(tmp_path / "book.yaml", use_profile=False)


def by_name(data):
    return {e["name"]: e for e in data["entries"]}


def test_finds_people_and_places_and_skips_common_words(bk):
    e = by_name(cx.scan(bk))
    assert {"Mira Vance", "Dray", "Fenwick Harbor", "Salt Inn"} <= set(e)
    assert e["Mira Vance"]["aliases"] == ["Mira"] and e["Mira Vance"]["type"] == "character"
    assert e["Fenwick Harbor"]["type"] == "place" and e["Salt Inn"]["type"] == "place"
    for word in ("Then", "But", "Monday", "She", "Nothing", "The", "Captain", "Strength", "Wisdom", "Status"):
        assert word not in e                                    # stop words, weekdays and stat-box labels are not names


def test_counts_and_first_last_per_chapter(bk):
    m = by_name(cx.scan(bk))["Mira Vance"]
    assert m["chapters"] == {1: 4, 2: 3} and m["count"] == 7 and (m["first"], m["last"], m["spread"]) == (1, 2, 2)
    d = by_name(cx.scan(bk))["Dray"]
    assert d["chapters"] == {1: 2, 2: 3}


def test_min_mentions(bk):
    assert "Salt Inn" not in by_name(cx.scan(bk, min_mentions=3))


def test_codex_yaml_add_merge_ignore_and_type(bk):
    cx.update_entry(bk, "Dray", type="place", notes="Not a person, apparently.")
    cx.merge_into(bk, "Salt Inn", "Fenwick Harbor")
    cx.ignore_name(bk, "Mira Vance")
    cx.update_entry(bk, "Ferry", type="thing", aliases=["the ferry"])
    e = by_name(cx.scan(bk))
    assert e["Dray"]["type"] == "place" and e["Dray"]["notes"].startswith("Not a person")
    assert "Salt Inn" not in e and "Salt Inn" in e["Fenwick Harbor"]["aliases"]
    assert e["Fenwick Harbor"]["count"] == 3 + 2                # the merged spelling counts too
    assert "Mira Vance" not in e
    assert e["Ferry"]["count"] == 3 and e["Ferry"]["type"] == "thing"      # lower-case alias matches any case
    assert (bk.base / "codex.yaml").is_file()
    cx.ignore_name(bk, "Mira Vance", undo=True)
    assert "Mira Vance" in by_name(cx.scan(bk))


def test_bad_codex_yaml_is_a_clear_error(bk):
    (bk.base / "codex.yaml").write_text("entries: [{type: place}]\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="needs a name"):
        cx.scan(bk)
    (bk.base / "codex.yaml").write_text("entries: [{name: X, type: dragon}]\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="type of"):
        cx.scan(bk)


def test_mentions_have_snippets_and_chapter_files(bk):
    r = cx.mentions(bk, "Dray")
    assert [m["index"] for m in r["mentions"]] == [1, 2]
    assert r["mentions"][0]["rel"] == "chapters/01.md" and "Dray" in r["mentions"][0]["snippets"][0]
    assert len(r["mentions"][1]["snippets"]) == 3
    with pytest.raises(ConfigError):
        cx.mentions(bk, "Nobody Atall")


def test_timeline_has_debuts_events_and_busiest(bk):
    cx.add_event(bk, 2, "The ferry sails", "at dusk", ["Dray"])
    t = cx.scan(bk)["timeline"]
    assert "Mira Vance" in t[0]["debuts"] and "Dray" in t[0]["debuts"] and t[1]["debuts"] == []
    assert t[1]["events"][0]["title"] == "The ferry sails" and t[0]["busiest"][0] == "Mira Vance"
    with pytest.raises(ConfigError):
        cx.add_event(bk, 1, "  ")
    cx.delete_event(bk, 0)
    assert cx.scan(bk)["timeline"][1]["events"] == []


def test_search_and_exports(bk, tmp_path):
    data = cx.scan(bk)
    assert [e["name"] for e in cx.search(data, "fenwick")] == ["Fenwick Harbor"]
    assert all(e["type"] == "place" for e in cx.search(data, "", "place"))
    md, cs = cx.write_exports(bk, tmp_path / "out", data)
    assert "Mira Vance" in md.read_text() and "Timeline" in md.read_text()
    assert cs.read_text().splitlines()[0].startswith("name,type,aliases")


def test_import_series_bible_and_dramatis(bk):
    (bk.base / "output").mkdir()
    (bk.base / "output" / "grok-bible.md").write_text(
        "# Grok bible draft\n\n## Characters\n\n- **Mira Vance** (lead): A ferry rider. Relationships: Dray.\n- **Edda Roe** (cook): Runs the Salt Inn.\n\n"
        "## Places\n\n- **Fenwick Harbor**: A grey harbor.\n\n## Terms\n\n- **Ferrybell**: a bell.\n", encoding="utf-8")
    bk.data["dramatis_personae"] = [{"name": "Edda Roe", "description": "dup"}, {"name": "Tam Ibsen", "description": "Dock clerk."}]
    assert len(cx.bible_candidates(bk)) == 4
    assert cx.import_bible(bk) == 4
    assert cx.import_bible(bk) == 0                              # a second import adds nothing
    e = by_name(cx.scan(bk))
    assert e["Edda Roe"]["type"] == "character" and e["Edda Roe"]["notes"] == "Runs the Salt Inn."
    assert "Ferrybell" not in e


def test_works_without_any_key_or_network(bk, monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    assert cx.scan(bk)["entries"]


def test_cli(bk, capsys):
    from seriousbooks_toolkit.cli import main
    assert main(["codex", str(bk.base)]) == 0
    out = capsys.readouterr().out
    assert "Mira Vance" in out and "Fenwick Harbor" in out
    assert main(["codex", str(bk.base), "dray"]) == 0
    out = capsys.readouterr().out
    assert "chapter 1" in out and "chapter 2" in out and "Dray" in out
    assert main(["codex", str(bk.base), "--merge", "Salt Inn", "Fenwick Harbor", "--event", "1:Arrival", "--export"]) == 0
    assert (bk.base / "output" / "codex.md").is_file() and "Arrival" in (bk.base / "codex.yaml").read_text()
    assert main(["codex", str(bk.base), "--type", "place"]) == 0


def test_example_book_codex_file_loads():
    root = Path(__file__).resolve().parent.parent / "examples" / "sample-book"
    book = load_config(root / "book.yaml", use_profile=False)
    e = by_name(cx.scan(book))
    assert e["Wren Tolliver"]["count"] >= 3 and e["Old Hobb"]["type"] == "character" and e["Marrow Bay"]["type"] == "place"
    assert any(ev["title"] == "The lamp goes out" for t in cx.scan(book)["timeline"] for ev in t["events"])


def test_gui_endpoints(bk):
    import json
    from tests.test_modules import _gui
    httpd, base, token, call = _gui(bk.base)
    try:
        q = "?path=" + str(bk.base)
        d = json.loads(call("/api/codex" + q)[1])
        assert {e["name"] for e in d["entries"]} >= {"Mira Vance", "Dray"} and d["n_chapters"] == 2 and "timeline" in d
        d = json.loads(call("/api/codex/entry" + q + "&name=Dray")[1])
        assert d["mentions"][0]["rel"] == "chapters/01.md"
        post = lambda b: call("/api/codex", {"path": str(bk.base), **b})  # noqa: E731
        assert post({"action": "update", "name": "Dray", "type": "place", "aliases": "Cap, the Captain", "notes": "n"})[0] == 200
        assert post({"action": "add_event", "chapter": 2, "title": "Sail", "entries": "Dray"})[0] == 200
        d = json.loads(call("/api/codex" + q)[1])
        dray = next(e for e in d["entries"] if e["name"] == "Dray")
        assert dray["type"] == "place" and dray["aliases"] == ["Cap", "the Captain"] and d["events_raw"][0]["title"] == "Sail"
        assert post({"action": "delete_event", "index": 0})[0] == 200
        assert post({"action": "merge", "name": "Salt Inn", "into": "Fenwick Harbor"})[0] == 200
        assert post({"action": "ignore", "name": "Mira Vance"})[0] == 200
        code, body = post({"action": "export"})
        assert code == 200 and "output/codex.md" in json.loads(body)["files"]
        assert post({"action": "update", "name": "X", "type": "dragon"})[0] == 400
        assert call("/api/codex" + q, tok="wrong")[0] == 403
    finally:
        httpd.shutdown()


def test_the_prefix_is_merged_with_the_bare_name(bk):
    (bk.base / "chapters" / "03.md").write_text("# Three\n\nThe Lamp was lit. The Lamp stayed lit. Lamp light filled the room, and the Lamp glowed.\n", encoding="utf-8")
    cx.update_entry(bk, "The Lamp", type="thing")
    e = by_name(cx.scan(bk))
    assert "Lamp" not in e and "Lamp" in e["The Lamp"]["aliases"]


def test_contractions_and_possessives_do_not_make_extra_entries(tmp_path):
    (tmp_path / "chapters").mkdir()
    (tmp_path / "chapters" / "01.md").write_text("""# One

I'm Mira Solenne, said the woman at the gate. I'd seen Mira Solenne before. I'll tell you about Mira Solenne.
It's Mira Solenne again, and Mira Solenne's lantern was lit. Mira Solenne's coat was wet. He's Tomas Reed, and Tomas Reed's dog barked.
We've heard of Tomas Reed. They're with Tomas Reed. The Mira Solenne affair. But Tomas Reed said nothing. Let's ask Tomas Reed.
""", encoding="utf-8")
    (tmp_path / "book.yaml").write_text(yaml.safe_dump({"title": "Contractions", "author": "Ann Invented", "profile": False}), encoding="utf-8")
    names = {e["name"] for e in cx.scan(load_config(tmp_path / "book.yaml", use_profile=False))["entries"]}
    assert "Mira Solenne" in names and "Tomas Reed" in names
    assert not [n for n in names if "'" in n or "\u2019" in n or n.split()[0] in ("I'm", "It's", "He's", "We've", "They're", "Let's", "The", "But")]


def test_clean_tokens_edges():
    assert cx._clean_tokens("I\u2019m Mira Solenne") == ["Mira", "Solenne"]
    assert cx._clean_tokens("Mira Solenne's") == ["Mira", "Solenne"]
    assert cx._clean_tokens("Mr. Hobb") == ["Hobb"]
    assert cx._clean_tokens("Jones") == ["Jones"]                 # ends in s but has no apostrophe
    assert cx._clean_tokens("The") == []
