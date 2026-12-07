"""LitRPG stat and inventory tracker."""
import json

import pytest
import yaml

from seriousbooks_toolkit import statbox, tracker as tr
from seriousbooks_toolkit.config import ConfigError, load_config

CH1 = '''# Chapter One: The Gate

```stats Wren Tolliver
Level: 4
Strength: 12
Agility: 9
Gold: 100
HP: 40/40
Skills: Knots, Lockpick
```

```item Brass Key
Quality: Common
```

```system
Strength: +3
Gold: -20
```
'''
CH2 = '''# Chapter Two: The Tower

```levelup
Level: 4 -> 5
Strength: 15 (+3)
```

```skill Shadowstep
Level: 1
```

```system
New skill: Night Eyes
Used: Brass Key
Used: Healing Potion
```

```stats Wren
Level: 5
Strength: 19
Gold: 90
HP: 12/50
Skills: Knots, Lockpick, Shadowstep, Night Eyes, Fire Bolt
```
'''
CH3 = '''# Chapter Three: The Roof

```stats Wren Tolliver
Level: 3
Strength: 15
```

```system track=off
Strength: 999
```
'''


@pytest.fixture
def book(proj):
    for f in (proj / "chapters").glob("*"):
        f.unlink()
    (proj / tr.TRACKER_FILE).unlink(missing_ok=True)
    for i, t in enumerate((CH1, CH2, CH3), 1):
        (proj / "chapters" / f"0{i}-c.md").write_text(t, encoding="utf-8")
    return proj


def warns(res, kind=None):
    return [w for w in res["warnings"] if kind in (None, w["kind"])]


def test_parse_value_shapes():
    assert tr.parse_value("+10") == {"delta": 10.0, "total": None, "frm": None}
    assert tr.parse_value("-5 (total 40)")["total"] == 40
    assert tr.parse_value("15 -> 20") == {"frm": 15.0, "total": 20.0, "delta": None}
    assert tr.parse_value("15 (+5)") == {"total": 15.0, "delta": 5.0, "frm": None}
    assert tr.parse_value("120/500")["total"] == 120 and tr.parse_value("1,250")["total"] == 1250
    assert tr.parse_value("Out") is None


def test_follows_one_character_and_merges_first_name(book):
    res = tr.analyze(load_config(book / "book.yaml"))
    assert [c["name"] for c in res["characters"]] == ["Wren Tolliver"]       # "Wren" is the same person
    c = res["characters"][0]
    lvl = next(s for s in c["stats"] if s["stat"] == "Level")
    assert lvl["cells"]["1"]["value"] == 4 and lvl["cells"]["2"]["value"] == 5 and lvl["cells"]["2"]["delta"] == 1
    assert {s["name"] for s in c["skills"]} >= {"Knots", "Shadowstep", "Night Eyes"}
    assert next(i for i in c["items"] if i["name"] == "Brass Key")["qty"] == 0
    assert res["boxes"] == 8 and res["skipped"] == 1


def test_warnings(book):
    res = tr.analyze(load_config(book / "book.yaml"))
    text = " | ".join(w["text"] for w in res["warnings"])
    assert "Strength shows 15, but 12 (ch 1) +3 (ch 1) +3 (ch 2) = 18" in text            # total != earlier + deltas
    assert [w for w in warns(res, "level_down") if w["chapter"] == 3]                      # level 5 -> 3
    assert [w for w in warns(res, "item_no_gain") if w["subject"] == "Healing Potion"]     # used, never gained
    assert not [w for w in warns(res, "item_no_gain") if w["subject"] == "Brass Key"]      # gained, then used: fine
    assert [w for w in warns(res, "skill_no_gain") if w["subject"] == "Fire Bolt"]         # listed, never gained
    assert not [w for w in warns(res, "skill_no_gain") if w["subject"] == "Night Eyes"]
    assert not any(w["subject"] == "HP" for w in res["warnings"])                          # hit points go up and down
    assert not any("999" in w["text"] for w in res["warnings"])                            # track=off box skipped
    assert all(w["find"] for w in res["warnings"])


def test_negative_gold_and_used_more_than_gained(book):
    (book / "chapters" / "04-x.md").write_text('''# Four

```stats Wren Tolliver
Gold: -500
```

```item Rope x2
```

```system
Used: Rope x5
```
''')
    res = tr.analyze(load_config(book / "book.yaml"))
    assert [w for w in warns(res, "negative") if w["chapter"] == 4] or [w for w in warns(res, "mismatch") if w["chapter"] == 4]
    assert any("only 2 gained" in w["text"] for w in warns(res, "item_no_gain"))


def test_corrections_notes_and_fine(book):
    b = load_config(book / "book.yaml")
    tr.add_correction(b, 2, "Wren Tolliver", "stat", "Strength", 15, "trained off the page")
    tr.add_correction(b, 2, "Wren Tolliver", "item", "Healing Potion", 1)
    tr.add_correction(b, 2, "Wren Tolliver", "skill", "Fire Bolt")
    tr.add_correction(b, 3, "Wren Tolliver", "note", "", note="check this")
    res = tr.analyze(b)
    texts = " ".join(w["text"] for w in res["warnings"])
    assert "Strength shows 15, but 12" not in texts                          # silenced by the correction
    assert not [w for w in warns(res, "item_no_gain") if w["subject"] == "Healing Potion"]
    assert not [w for w in warns(res, "skill_no_gain") if w["subject"] == "Fire Bolt"]
    assert res["notes"][0]["text"] == "check this" and len(res["corrections"]) == 3
    one = warns(res, "level_down")[0]
    tr.mark_fine(b, one["id"])
    assert tr.analyze(b)["open_warnings"] == res["open_warnings"] - 1
    tr.mark_fine(b, one["id"], undo=True)
    assert tr.analyze(b)["open_warnings"] == res["open_warnings"]
    tr.remove_entry(b, "corrections", 0)
    assert len(tr.analyze(b)["corrections"]) == 2
    for bad in (("stat", "Strength", "lots"), ("bogus", "x", 1), ("stat", "", 1)):
        with pytest.raises(ConfigError):
            tr.add_correction(b, 1, "Wren", bad[0], bad[1], bad[2])
    assert (book / (tr.TRACKER_FILE + ".bak")).is_file()


def test_character_row_and_aliases_file(book):
    (book / "chapters" / "05-y.md").write_text('''# Five

```system
Character: Old Hobb
Level: 9
```

```system
Character: The Keeper
Level: 9
```
''')
    d = tr.load_file(load_config(book / "book.yaml"))
    d["characters"] = {"Old Hobb": ["The Keeper"]}
    tr.save_file(load_config(book / "book.yaml"), d)
    res = tr.analyze(load_config(book / "book.yaml"))
    assert {c["name"] for c in res["characters"]} == {"Wren Tolliver", "Old Hobb"}


def test_settings_and_optout_class():
    box = statbox.parse_box("system", "track=off Keeper's Notice", "Lamp: Out")
    assert box.track is False and box.title == "Keeper's Notice"
    html = statbox.to_epub_html(box)
    assert "sbx-notrack" in html
    import re
    assert statbox.from_epub_html(statbox._DIV.search(html)).track is False
    assert statbox.parse_box("system", "", "A: 1").track is True


def test_volatile_setting(book):
    raw = yaml.safe_load((book / "book.yaml").read_text())
    raw["litrpg_tracker"] = {"volatile": ["strength"]}
    (book / "book.yaml").write_text(yaml.safe_dump(raw))
    res = tr.analyze(load_config(book / "book.yaml"))
    assert not [w for w in warns(res, "mismatch") if w["subject"].startswith("Strength")]
    raw["litrpg_tracker"] = {"nonsense": 1}
    (book / "book.yaml").write_text(yaml.safe_dump(raw))
    with pytest.raises(ConfigError):
        tr.analyze(load_config(book / "book.yaml"))


def test_cli_and_endpoint(book, capsys):
    from seriousbooks_toolkit.cli import main
    assert main(["tracker", str(book)]) == 0
    out = capsys.readouterr().out
    assert "Wren Tolliver" in out and "warning(s)" in out and "Level" in out
    from tests.test_modules import _gui
    httpd, base, token, call = _gui(book)
    try:
        d = json.loads(call("/api/tracker?path=" + str(book))[1])
        assert d["open_warnings"] >= 4 and d["chapters"][1]["rel"].endswith("02-c.md")
        wid = d["warnings"][0]["id"]
        assert json.loads(call("/api/tracker", {"path": str(book), "action": "fine", "id": wid})[1])["open_warnings"] == d["open_warnings"] - 1
        code, body = call("/api/tracker", {"path": str(book), "action": "correct", "chapter": 2, "character": "Wren Tolliver",
                                           "kind": "stat", "name": "Strength", "value": 15})
        assert code == 200 and len(json.loads(body)["corrections"]) == 1
        assert call("/api/tracker", {"path": str(book), "action": "correct", "chapter": 2, "kind": "stat", "name": "S", "value": "x"})[0] == 400
        assert json.loads(call("/api/tracker", {"path": str(book), "action": "remove", "which": "corrections", "index": 0})[1])["corrections"] == []
        assert call("/api/tracker", {"path": str(book), "action": "nope"})[0] == 400
    finally:
        httpd.shutdown()


def test_sample_book_is_clean(proj):
    res = tr.analyze(load_config(proj / "book.yaml"))
    assert res["characters"][0]["name"] == "Wren Tolliver" and res["open_warnings"] == 0 and res["skipped"] == 1
    assert res["notes"]
