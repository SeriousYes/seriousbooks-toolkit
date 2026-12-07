"""Writing checks: offline counting of repeats, -ly adverbs, fillers, long sentences, openers and dialogue tags."""
import json
import shutil

import pytest
import yaml

from seriousbooks_toolkit import writing as wr
from seriousbooks_toolkit.config import ConfigError, load_config

ROUGH = '''# Chapter One: A Rough Page

Wren walked slowly down the path and quietly opened the gate. She just wanted to see the lamp. She really wanted it to be fine. She very much hoped so.

Wren looked at the sea. Wren looked at the sky. Wren looked at the keeper. Then the keeper looked at Wren, and the keeper looked at the lamp for a very long while.

"Where is it?" Hobb hissed. "I don't know," Wren snarled. "Then look!" he barked. "I am," she growled, "I really am." "Good," Hobb said. "Find it," he retorted.

The lighthouse stood at the edge of the bay where the old keepers had told stories about the way the water moved beneath the rocks and the way the wind carried the smell of salt and tar and rope across the long grey harbour wall until the whole of the evening felt as though it had been soaked in the memory of every boat that had ever left and never come home again.

She turned quickly. She ran swiftly. She jumped nervously. She hid carefully.

It was just a lamp that was very old that was just very dim and that was really just quite bad that night. It was just so. It really was.

```quest Goblin Hunt
Reward: just very really suddenly slowly slowly slowly slowly
```

```chat Wren and Hobb
Wren: really really really really
Hobb: just just just just
```
'''


@pytest.fixture
def rough(proj):
    for f in (proj / "chapters").glob("*"):
        f.unlink()
    (proj / wr.IGNORE_FILE).unlink(missing_ok=True)
    raw = yaml.safe_load((proj / "book.yaml").read_text())
    raw.pop("writing_checks", None)
    (proj / "book.yaml").write_text(yaml.safe_dump(raw))
    (proj / "chapters" / "01-rough.md").write_text(ROUGH, encoding="utf-8")
    return proj


def kinds(res, ch=0):
    return {i["kind"] for i in res["chapters"][ch]["issues"]}


def test_every_check_fires(rough):
    res = wr.check_book(load_config(rough / "book.yaml"))
    assert kinds(res) == {"repeat", "ly", "filler", "long", "opener", "tags"}
    labels = [i["label"] for i in res["chapters"][0]["issues"]]
    assert any("looked at the" in x for x in labels)
    assert any("start with \u201cshe\u201d" in x for x in labels)
    assert any("73 words" in x for x in labels) or any("sentence of" in x for x in labels)
    assert any("dialogue tags" in x for x in labels)
    ly = [i for i in res["chapters"][0]["issues"] if i["kind"] == "ly"][0]
    assert "slowly" in ly["detail"] and ly["count"] >= 5
    assert res["total"] == sum(res["totals"].values()) > 8


def test_boxes_and_story_blocks_are_ignored(rough):
    res = wr.check_book(load_config(rough / "book.yaml"))
    text = " ".join(e["snippet"] for i in res["chapters"][0]["issues"] for e in i["examples"])
    assert "Reward" not in text and "Hobb: just" not in text
    fillers = {i["word"]: i["count"] for i in res["chapters"][0]["issues"] if i["kind"] == "filler"}
    assert fillers["just"] <= 8 and fillers["really"] <= 5      # the box and chat text would have added 5+ each


def test_clean_chapter_has_no_issues(proj):
    for f in (proj / "chapters").glob("*"):
        f.unlink()
    (proj / "chapters" / "01-calm.md").write_text("# One\n\nThe lamp was lit. Wren climbed the stairs, tired but glad. "
                                                  "Outside, the sea kept its own counsel and the gulls argued.\n", encoding="utf-8")
    assert wr.check_book(load_config(proj / "book.yaml"))["total"] == 0


def test_thresholds_from_book_and_master(rough):
    book = load_config(rough / "book.yaml")
    assert wr.settings_for(book)["long_sentence_words"] == 40
    raw = yaml.safe_load((rough / "book.yaml").read_text())
    raw["writing_checks"] = {"long_sentence_words": 200, "ly_per_1000": 0, "filler_words": ["just"], "opener_run": 0}
    (rough / "book.yaml").write_text(yaml.safe_dump(raw))
    res = wr.check_book(load_config(rough / "book.yaml"))
    assert not kinds(res) & {"long", "ly", "opener"}
    assert {i["word"] for i in res["chapters"][0]["issues"] if i["kind"] == "filler"} <= {"just"}


def test_master_default_then_book_override(rough):
    from seriousbooks_toolkit import settings_master as sm
    from seriousbooks_toolkit.gui import master_dir_for
    master_dir_for("")
    sm.save_default(load_config(rough / "book.yaml"), "writing_checks.long_sentence_words", 500)
    book = load_config(rough / "book.yaml")
    assert wr.settings_for(book)["long_sentence_words"] == 500
    assert sm.state(book, ["writing_checks.long_sentence_words"])["keys"]["writing_checks.long_sentence_words"]["state"] == "master"
    wr.save_book_settings(book, {"long_sentence_words": 30})
    book = load_config(rough / "book.yaml")
    assert wr.settings_for(book)["long_sentence_words"] == 30
    sm.use_master(book, "writing_checks.long_sentence_words")
    assert wr.settings_for(load_config(rough / "book.yaml"))["long_sentence_words"] == 500


def test_bad_settings_refused(rough):
    book = load_config(rough / "book.yaml")
    for bad in ({"long_sentence_words": "lots"}, {"nonsense": 1}, {"opener_run": -1}):
        with pytest.raises(ConfigError):
            wr.save_book_settings(book, bad)
    assert "writing_checks" not in yaml.safe_load((rough / "book.yaml").read_text())
    wr.save_book_settings(book, {"filler_words": ["that=abc"]})            # a bad per-word limit is caught when the check runs
    with pytest.raises(ConfigError):
        wr.check_book(load_config(rough / "book.yaml"))


def test_mark_as_fine_is_remembered(rough):
    book = load_config(rough / "book.yaml")
    first = wr.check_book(book)["chapters"][0]["issues"]
    one, word = first[0], next(i for i in first if i["kind"] == "filler")
    wr.mark_fine(book, one["id"], one["label"])
    wr.ignore_word(book, "filler", word["word"])
    again = wr.check_book(book)
    assert one["id"] not in {i["id"] for i in again["chapters"][0]["issues"]}
    assert word["word"] not in {i["word"] for i in again["chapters"][0]["issues"] if i["kind"] == "filler"}
    assert again["hidden"] >= 2 and (rough / wr.IGNORE_FILE).is_file()
    shown = wr.check_book(book, include_fine=True)["chapters"][0]["issues"]
    assert any(i.get("fine") for i in shown)
    wr.mark_fine(book, one["id"], undo=True)
    wr.ignore_word(book, "filler", word["word"], undo=True)
    assert wr.check_book(book)["total"] == len([i for i in first])
    assert not (rough / wr.IGNORE_FILE).exists()
    with pytest.raises(ConfigError):
        wr.ignore_word(book, "long", "x")


def test_cli(rough, capsys):
    from seriousbooks_toolkit.cli import main
    assert main(["writing", str(rough), "--kind", "ly,tags"]) == 0
    out = capsys.readouterr().out
    assert "-ly adverbs" in out and "dialogue tags" in out and "Totals:" in out
    assert main(["writing", str(rough), "--kind", "oops"]) != 0


def test_endpoint(rough):
    from tests.test_modules import _gui
    httpd, base, token, call = _gui(rough)
    try:
        q = "?path=" + str(rough)
        d = json.loads(call("/api/writing" + q)[1])
        assert d["total"] > 5 and "writing_checks.opener_run" in d["master"]["keys"]
        it = d["chapters"][0]["issues"][0]
        ex = it["examples"][0]
        assert ex["find"] and ex["snippet"]
        code, body = call("/api/writing", {"path": str(rough), "action": "fine", "id": it["id"], "label": it["label"]})
        assert code == 200 and json.loads(body)["hidden"] == 1
        assert call("/api/writing", {"path": str(rough), "action": "save_settings", "values": {"long_sentence_words": "x"}})[0] == 400
        assert call("/api/writing", {"path": str(rough), "action": "save_settings", "values": {"long_sentence_words": 20}})[0] == 200
        assert call("/api/writing", {"path": str(rough), "action": "save_default", "key": "opener_run", "value": 5})[0] == 200
        assert call("/api/writing", {"path": str(rough), "action": "save_default", "key": "bogus", "value": 5})[0] == 400
        assert call("/api/writing", {"path": str(rough), "action": "use_master", "key": "long_sentence_words"})[0] == 200
        assert call("/api/chapter?path=" + str(rough) + "&rel=" + d["chapters"][0]["rel"])[0] == 200
    finally:
        httpd.shutdown()


def test_sample_book_works(proj):
    res = wr.check_book(load_config(proj / "book.yaml"))
    assert res["chapters"] and res["settings"]["long_sentence_words"] == 35      # from the example book.yaml
    assert res["hidden"] >= 1                                                    # the example writing-ignore.yaml
