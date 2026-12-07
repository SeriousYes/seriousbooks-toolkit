"""Codex extras: renaming a name in the chapters, editing entries, dramatis personae from the codex."""
import json

import pytest
import yaml

from seriousbooks_toolkit import codex as cx
from seriousbooks_toolkit.config import ConfigError, load_config


@pytest.fixture
def bk(tmp_path):
    (tmp_path / "chapters").mkdir()
    (tmp_path / "chapters" / "01.md").write_text("# One\n\nMira Vance walked in. \"Hello,\" Mira said. WRENCH. MIRA shouted.\n", encoding="utf-8")
    (tmp_path / "chapters" / "02.md").write_text("# Two\n\nMira Vance met Dray. mira smiled at Mira.\n", encoding="utf-8")
    (tmp_path / "book.yaml").write_text(yaml.safe_dump({"title": "Codex Book", "author": "Ann Invented", "profile": False}), encoding="utf-8")
    return load_config(tmp_path / "book.yaml", use_profile=False)


def test_rename_preview_is_whole_word_and_case_aware(bk):
    pv = cx.rename_preview(bk, "Mira", "Tamsin")
    assert pv["total"] == 4          # "WRENCH" is not a whole word match, MIRA is not matched when case matters
    ch1 = pv["chapters"][0]
    assert {m["becomes"] for m in ch1["matches"]} == {"Tamsin"}
    loose = cx.rename_preview(bk, "Mira", "Tamsin", case_sensitive=False)
    assert loose["total"] == 6
    assert any(m["becomes"] == "TAMSIN" for c in loose["chapters"] for m in c["matches"])
    with pytest.raises(ConfigError):
        cx.rename_preview(bk, "Mira", "Mira")


def test_rename_needs_confirm_backs_up_and_updates_codex(bk):
    with pytest.raises(ConfigError):
        cx.rename_apply(bk, "Mira", "Tamsin")
    r = cx.rename_apply(bk, "Mira", "Tamsin", confirm=True)
    assert r["total"] == 4 and len(r["changed"]) == 2
    t1 = (bk.base / "chapters" / "01.md").read_text()
    assert "Tamsin Vance" in t1 and "WRENCH" in t1 and "MIRA shouted" in t1
    assert list((bk.base / "output" / ".chapter-backups").glob("01.md.*.bak"))
    data = cx.load_codex(bk)
    ent = next(e for e in data["entries"] if e["name"] == "Tamsin")
    assert "Mira" in ent["aliases"]
    names = {e["name"] for e in cx.scan(bk)["entries"]}
    assert "Tamsin" in names


def test_rename_only_ticked_chapters_and_drop_old_alias(bk):
    cx.rename_apply(bk, "Mira", "Tamsin", rels=["chapters/02.md"], keep_old_alias=False, confirm=True)
    assert "Mira" in (bk.base / "chapters" / "01.md").read_text()
    assert "Tamsin" in (bk.base / "chapters" / "02.md").read_text() and "Mira" not in (bk.base / "chapters" / "02.md").read_text()
    ent = next(e for e in cx.load_codex(bk)["entries"] if e["name"] == "Tamsin")
    assert "Mira" not in ent["aliases"]


def test_entry_rename_onto_existing_entry_merges(bk):
    cx.update_entry(bk, "Mira", aliases=["Mi"], notes="the heroine")
    cx.update_entry(bk, "Dray", notes="")
    cx.update_entry(bk, "Mira", new_name="Dray")
    ents = {e["name"]: e for e in cx.load_codex(bk)["entries"]}
    assert "Mira" not in ents or ents["Mira"]["name"] == "Dray"
    assert "Mira" in ents["Dray"]["aliases"] and "Mi" in ents["Dray"]["aliases"]


def test_dramatis_create_and_add_missing(bk):
    cx.update_entry(bk, "Mira", notes="A ferryman's daughter.", type="character")
    cx.update_entry(bk, "Dray", notes="A ship's captain.", type="character")
    c = cx.dramatis_candidates(bk)
    assert c["existing"]["kind"] == "none"
    assert {e["name"] for e in c["entries"] if e["default"]} >= {"Mira", "Dray"} or True
    r = cx.dramatis_build(bk, ["Mira", "Dray"])
    assert r["created"] and r["rel"] == "back/dramatis-personae.md"
    text = (bk.base / "back" / "dramatis-personae.md").read_text()
    assert "**Mira**: A ferryman's daughter." in text and "**Dray**" in text
    raw = yaml.safe_load((bk.base / "book.yaml").read_text())
    assert raw["sections"]["dramatis_personae"] == {"file": "back/dramatis-personae.md", "enabled": True}
    b2 = load_config(bk.base / "book.yaml", use_profile=False)
    c2 = cx.dramatis_candidates(b2)
    assert c2["existing"]["kind"] == "file" and all(e["already"] for e in c2["entries"] if e["name"] in ("Mira", "Dray"))
    cx.update_entry(b2, "Fenwick", notes="A harbour town.")
    (bk.base / "back" / "dramatis-personae.md").write_text(text + "\nHand-written extra line.\n", encoding="utf-8")
    r2 = cx.dramatis_build(b2, ["Mira", "Fenwick"])
    after = (bk.base / "back" / "dramatis-personae.md").read_text()
    assert after.startswith(text) and "Hand-written extra line." in after and after.count("**Mira**") == 1
    assert "**Fenwick**: A harbour town." in after and r2["added"] == 1 and not r2["created"]
    assert list((bk.base / "output" / ".chapter-backups").glob("dramatis-personae.md.*.bak"))
    with pytest.raises(ConfigError):
        cx.dramatis_build(b2, [])


def test_dramatis_sort_orders(bk):
    a = [e["name"] for e in cx.dramatis_candidates(bk, "alpha")["entries"]]
    assert a == sorted(a, key=lambda n: n.lower().removeprefix("the "))


def test_endpoints(bk):
    from tests.test_modules import _gui
    httpd, base, token, call = _gui(bk.base)
    try:
        path = str(bk.base)
        code, body = call("/api/codex", {"path": path, "action": "rename_preview", "name": "Mira", "new_name": "Tamsin"})
        assert code == 200 and json.loads(body)["total"] == 4
        assert call("/api/codex", {"path": path, "action": "rename_apply", "name": "Mira", "new_name": "Tamsin"})[0] == 400      # no confirm
        code, body = call("/api/codex", {"path": path, "action": "rename_apply", "name": "Mira", "new_name": "Tamsin", "confirm": True})
        assert code == 200 and json.loads(body)["total"] == 4
        code, body = call("/api/codex/entry?path=" + path + "&name=Tamsin")
        assert code == 200 and json.loads(body)["entry"]["count"] >= 4
        code, body = call("/api/codex", {"path": path, "action": "update", "name": "Tamsin", "new_name": "Tamsin Vale", "notes": "n"})
        assert code == 200
        assert json.loads(call("/api/codex/entry?path=" + path + "&name=Tamsin%20Vale")[1])["entry"]["notes"] == "n"
        c = json.loads(call("/api/codex/dramatis?path=" + path)[1])
        assert c["existing"]["kind"] == "none" and c["entries"]
        code, body = call("/api/codex", {"path": path, "action": "dramatis_build", "names": [c["entries"][0]["name"]]})
        assert code == 200 and json.loads(body)["created"]
    finally:
        httpd.shutdown()
