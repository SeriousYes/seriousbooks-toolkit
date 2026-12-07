"""LitRPG stat and inventory tracker.

Reads the LitRPG boxes in your chapters in order (status sheets, level-ups, skills, items and system messages), follows
each character's levels, attributes, gold, skills and inventory from chapter to chapter, understands changes written as
``+10``, ``-5``, ``15 -> 20`` or ``15 (+5)``, and points out things that do not add up:

* a number that is not the earlier value plus the changes in between,
* a level that goes down,
* an item used that was never gained (or used more times than gained),
* a skill that shows up in a list without ever being gained,
* gold that goes below zero.

Name the character with the box title (``stats Wren Tolliver``) or a ``Character: Wren`` row; boxes without one belong to
the character named most recently. Add ``track=off`` after the box word to keep a box out of the tracker. Fix what it got
wrong (or record things that happened off the page) in ``litrpg-tracker.yaml`` next to ``book.yaml``::

    characters: {Wren Tolliver: [Wren]}          # other names for the same person
    corrections:                                  # applied at the start of that chapter
      - {chapter: 3, character: Wren Tolliver, stat: Strength, value: 22, note: "trained off the page"}
      - {chapter: 4, character: Wren Tolliver, item: Rope, qty: 1}
      - {chapter: 4, character: Wren Tolliver, skill: Knots}
    notes:
      - {chapter: 2, character: Wren Tolliver, text: "Check the gold total here."}
    fine: []                                      # warning ids marked as fine

Settings (``litrpg_tracker:`` in book.yaml, or the master defaults): ``volatile`` lists stats that go up and down all the time
(hit points and so on) and are never warned about; ``currency`` lists the stats that cannot go below zero.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from .config import Book, ConfigError
from .convert import load_chapters

TRACKER_FILE = "litrpg-tracker.yaml"
DEFAULTS = {
    "volatile": ["hp", "mp", "xp", "stamina", "energy", "sp", "light remaining"],
    "currency": ["gold", "silver", "copper", "coins", "money", "credits"],
}
READ_KINDS = {"stats", "levelup", "skill", "item", "system"}
_GENERIC_TITLE = re.compile(r"\b(status|stats?|sheet|screen|window|profile|character|menu|panel|summary|card|info|system|level\s*up!?|notification|inventory|skills?|items?)\b", re.I)
_NUM = r"\d[\d,]*(?:\.\d+)?"
_SIGN = "+\\-\u2212\u2013"
_ARROW = r"(?:\u2192|->|=>|>)"
SYN = {"lvl": "Level", "lv": "Level", "level": "Level", "exp": "XP", "xp": "XP", "experience": "XP", "hp": "HP", "health": "HP",
       "hit points": "HP", "mp": "MP", "mana": "MP"}
CHAR_KEYS = {"character", "name", "owner", "player", "hero", "who"}
SKILL_GAIN = {"new skill", "skill learned", "skill acquired", "skill gained", "skill unlocked", "skill obtained", "skill", "new ability",
              "ability learned", "ability gained", "new spell", "spell learned"}
SKILL_LIST = {"skills", "abilities", "spells"}
ITEM_GAIN = {"new item", "item acquired", "item obtained", "item gained", "item received", "item found", "item", "loot", "obtained",
             "acquired", "received", "found", "you receive", "you obtain"}
ITEM_USE = {"item used", "used", "consumed", "item consumed", "lost", "item lost", "dropped", "discarded", "item broken", "broken",
            "destroyed", "used item"}
INV_LIST = {"inventory", "items", "bag", "backpack", "pack"}


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def _fmt(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


# ---------------- settings and the correction file ----------------

def settings_for(book: Book) -> dict:
    raw = (book.data or {}).get("litrpg_tracker") or {}
    if not isinstance(raw, dict):
        raise ConfigError("litrpg_tracker: must be a mapping, for example litrpg_tracker: {volatile: [hp, mp]}")
    out = {k: list(v) for k, v in DEFAULTS.items()}
    for k, v in raw.items():
        if k not in DEFAULTS:
            raise ConfigError(f"litrpg_tracker.{k} is not a setting. Settings are: {', '.join(DEFAULTS)}.")
        if isinstance(v, str):
            v = [x.strip() for x in re.split(r"[,\n]", v) if x.strip()]
        if not isinstance(v, list):
            raise ConfigError(f"litrpg_tracker.{k} must be a list of stat names")
        out[k] = [str(x).strip().lower() for x in v if str(x).strip()]
    return out


def load_file(book: Book) -> dict:
    p = book.base / TRACKER_FILE
    try:
        d = yaml.safe_load(p.read_text(encoding="utf-8")) if p.is_file() else {}
    except yaml.YAMLError as e:
        raise ConfigError(f"{TRACKER_FILE} is not valid YAML: {e}") from e
    d = d if isinstance(d, dict) else {}
    out = {"characters": d.get("characters") if isinstance(d.get("characters"), dict) else {},
           "corrections": [c for c in (d.get("corrections") or []) if isinstance(c, dict)],
           "notes": [c for c in (d.get("notes") or []) if isinstance(c, dict)],
           "fine": [str(x) for x in (d.get("fine") or [])]}
    return out


def save_file(book: Book, d: dict) -> None:
    p = book.base / TRACKER_FILE
    if p.is_file():
        p.with_name(p.name + ".bak").write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
    body = {k: v for k, v in (("characters", d["characters"]), ("corrections", d["corrections"]), ("notes", d["notes"]), ("fine", d["fine"])) if v}
    p.write_text("# Stat tracker: corrections, notes and warnings marked as fine. Edit freely.\n"
                 + yaml.safe_dump(body, sort_keys=False, allow_unicode=True), encoding="utf-8")


def add_correction(book: Book, chapter: int, character: str, kind: str, name: str, value=None, note: str = "") -> None:
    if kind not in ("stat", "item", "skill", "note"):
        raise ConfigError("a correction is for a stat, an item, a skill or a note")
    if not str(name).strip() and kind != "note":
        raise ConfigError("say which stat, item or skill")
    d = load_file(book)
    row = {"chapter": int(chapter), "character": character.strip() or "(main character)"}
    if kind == "note":
        row["text"] = note.strip()
        if not row["text"]:
            raise ConfigError("write the note")
        d["notes"].append(row)
    else:
        row[kind] = str(name).strip()
        if kind == "stat":
            try:
                row["value"] = _num(str(value))
            except (TypeError, ValueError) as e:
                raise ConfigError("a stat correction needs a number") from e
            row["value"] = int(row["value"]) if float(row["value"]).is_integer() else row["value"]
        elif kind == "item":
            row["qty"] = int(value) if str(value or "").strip() else 1
        if note.strip():
            row["note"] = note.strip()
        d["corrections"].append(row)
    save_file(book, d)


def remove_entry(book: Book, which: str, index: int) -> None:
    d = load_file(book)
    if which not in ("corrections", "notes") or not 0 <= index < len(d[which]):
        raise ConfigError("nothing to remove there")
    del d[which][index]
    save_file(book, d)


def mark_fine(book: Book, wid: str, undo: bool = False) -> None:
    d = load_file(book)
    d["fine"] = [x for x in d["fine"] if x != wid]
    if not undo:
        d["fine"].append(wid)
    save_file(book, d)


# ---------------- reading rows ----------------

def parse_value(v: str) -> dict | None:
    """{total, delta, frm} from text such as '+10', '-5 (total 40)', '15 -> 20', '15 (+5)', '120/500', '7'."""
    v = re.sub(r"[*_`]", "", v or "").strip()
    m = re.match(rf"^([{_SIGN}])\s*({_NUM})\b(.*)$", v)
    if m:
        d = _num(m.group(2)) * (1 if m.group(1) == "+" else -1)
        t = re.search(rf"(?:total|now|=|{_ARROW}|to)\s*:?\s*({_NUM})", m.group(3), re.I)
        return {"delta": d, "total": _num(t.group(1)) if t else None, "frm": None}
    m = re.match(rf"^({_NUM})\s*{_ARROW}\s*({_NUM})", v)
    if m:
        return {"frm": _num(m.group(1)), "total": _num(m.group(2)), "delta": None}
    m = re.match(rf"^({_NUM})\s*\(\s*([{_SIGN}])\s*({_NUM})\s*\)", v)
    if m:
        return {"total": _num(m.group(1)), "delta": _num(m.group(3)) * (1 if m.group(2) == "+" else -1), "frm": None}
    m = re.match(rf"^({_NUM})\b", v)
    if m:
        return {"total": _num(m.group(1)), "delta": None, "frm": None}
    return None


def _name_qty(s: str) -> tuple[str, int]:
    s = re.sub(r"[\[\]*_`\"]", "", s).strip(" .")
    for pat, order in ((r"^(\d+)\s*[x\u00d7]\s*(.+)$", "qn"), (r"^(.+?)\s*[x\u00d7]\s*(\d+)$", "nq"), (r"^(.+?)\s*\((\d+)\)$", "nq"), (r"^(\d+)\s+(.+)$", "qn")):
        m = re.match(pat, s)
        if m:
            return (m.group(2).strip(), int(m.group(1))) if order == "qn" else (m.group(1).strip(), int(m.group(2)))
    return s, 1


def _names(s: str) -> list[tuple[str, int]]:
    out = []
    for part in re.split(r"[;,]", s):
        n, q = _name_qty(part)
        n = re.sub(r"\s*\(.*?\)\s*$", "", n).strip()
        if n and not n.lower() in ("none", "nothing", "empty", "-", "n/a"):
            out.append((n, q))
    return out


def _stat_name(key: str) -> str:
    k = re.sub(r"\s+", " ", key.strip().strip(":")).lower()
    return SYN.get(k) or key.strip().strip(":").title()


def _char_from_title(title: str) -> str:
    t = re.sub(r"['\u2019]s\b", "", title)
    t = _GENERIC_TITLE.sub(" ", t)
    t = re.sub(r"[^\w\s.-]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def box_events(box) -> list[dict]:
    """Observations in one box: {what: stat|skill_gain|skill_list|skill_level|item_gain|item_use|inv_list|char, ...}."""
    ev: list[dict] = []
    kind = box.kind
    title = (box.title or "").strip()
    from .statbox import KINDS
    default_title = KINDS[kind]["title"].lower()
    generic = title.lower() == default_title or not _char_from_title(title)
    rows = list(box.rows)
    explicit = next((r[2].strip() for r in rows if r[0] == "kv" and r[1].strip().lower() in CHAR_KEYS and r[2].strip()), "")
    char = explicit or (_char_from_title(title) if kind == "stats" and not generic else "")
    ev.append({"what": "char", "name": char, "snapshot": kind == "stats"})
    if kind == "skill" and not generic:
        ev.append({"what": "skill_gain", "name": _name_qty(title)[0], "find": title, "from_box": True})
    if kind == "item" and not generic:
        n, q = _name_qty(title)
        ev.append({"what": "item_gain", "name": n, "qty": q, "find": title, "from_box": True})
    in_inventory = bool(re.search(r"inventory|backpack|\bbag\b|\bitems\b", title, re.I)) and kind in ("stats", "system", "item")
    in_skills = bool(re.search(r"\bskills\b|abilities|spells", title, re.I)) and kind in ("stats", "system", "skill")
    skill_name = next((r[2].strip() for r in rows if r[0] == "kv" and r[1].strip().lower() == "name"), "")
    if kind == "skill" and generic and skill_name:
        ev.append({"what": "skill_gain", "name": skill_name, "find": skill_name, "from_box": True})
    if kind == "item" and generic and skill_name:
        n, q = _name_qty(skill_name)
        ev.append({"what": "item_gain", "name": n, "qty": q, "find": skill_name, "from_box": True})
    for r in rows:
        if r[0] == "kv":
            key, val = r[1].strip(), r[2].strip()
            lk = key.lower()
            find = f"{key} {val}"
            if lk in CHAR_KEYS:
                continue
            if lk == "name" and kind in ("skill", "item"):
                continue
            if lk in SKILL_GAIN:
                for n, _q in _names(val):
                    ev.append({"what": "skill_gain", "name": n, "find": find})
            elif lk in SKILL_LIST:
                ev.append({"what": "skill_list", "names": [n for n, _q in _names(val)], "find": find})
            elif lk in ITEM_GAIN:
                for n, q in _names(val):
                    ev.append({"what": "item_gain", "name": n, "qty": q, "find": find})
            elif lk in ITEM_USE:
                for n, q in _names(val):
                    ev.append({"what": "item_use", "name": n, "qty": q, "find": find})
            elif lk in INV_LIST:
                ev.append({"what": "inv_list", "items": _names(val), "find": find})
            elif kind == "skill" and lk in ("level", "rank", "lvl", "lv") and parse_value(val):
                pv = parse_value(val)
                ev.append({"what": "skill_level", "value": pv["total"] if pv["total"] is not None else None, "find": find})
            else:
                pv = parse_value(re.sub(r"^level\s*", "", val, flags=re.I)) if lk in SYN and SYN[lk] == "Level" else parse_value(val)
                if pv and not (re.match(r"^\d{1,2}:\d{2}", val)):
                    ev.append({"what": "stat", "stat": _stat_name(key), **pv, "find": find})
        elif r[0] == "li":
            txt = r[1].strip()
            if in_inventory:
                for n, q in _names(txt):
                    ev.append({"what": "inv_list", "items": [(n, q)], "find": txt, "partial": True})
            elif in_skills:
                ev.append({"what": "skill_list", "names": [n for n, _q in _names(txt)], "find": txt, "partial": True})
            else:
                ev.extend(_free_text(txt))
        elif r[0] == "msg":
            ev.extend(_free_text(r[1].strip()))
    return ev


def _free_text(t: str) -> list[dict]:
    t = re.sub(r"[*_`]", "", t).strip()
    out = []
    m = re.match(rf"^([{_SIGN}])\s*({_NUM})\s+([A-Za-z][A-Za-z '\u2019-]{{0,28}})$", t)
    if m:
        out.append({"what": "stat", "stat": _stat_name(m.group(3)), "delta": _num(m.group(2)) * (1 if m.group(1) == "+" else -1),
                    "total": None, "frm": None, "find": t})
        return out
    m = re.match(rf"^([A-Za-z][A-Za-z '\u2019-]{{0,28}}?)\s*([{_SIGN}])\s*({_NUM})$", t)
    if m:
        out.append({"what": "stat", "stat": _stat_name(m.group(1)), "delta": _num(m.group(3)) * (1 if m.group(2) == "+" else -1),
                    "total": None, "frm": None, "find": t})
        return out
    m = re.search(rf"\b(gained|received|earned|found|looted|obtained|lost|spent|paid)\s+({_NUM})\s+(gold|silver|copper|coins|xp|exp|credits)\b", t, re.I)
    if m:
        sign = -1 if m.group(1).lower() in ("lost", "spent", "paid") else 1
        out.append({"what": "stat", "stat": _stat_name(m.group(3)), "delta": sign * _num(m.group(2)), "total": None, "frm": None, "find": t})
        return out
    if re.search(r"\blevel\b", t, re.I):
        if re.search(r"\bgained\s+(?:a|one|1)\s+level\b", t, re.I):
            out.append({"what": "stat", "stat": "Level", "delta": 1.0, "total": None, "frm": None, "find": t})
        else:
            nums = re.findall(rf"({_NUM})", t)
            if len(nums) == 2 and re.search(_ARROW, t):
                out.append({"what": "stat", "stat": "Level", "frm": _num(nums[0]), "total": _num(nums[1]), "delta": None, "find": t})
            elif len(nums) == 1:
                out.append({"what": "stat", "stat": "Level", "total": _num(nums[0]), "delta": None, "frm": None, "find": t})
    return out


# ---------------- following the numbers ----------------

class _Stat:
    def __init__(self, name: str):
        self.name, self.val, self.trail, self.cells = name, None, [], {}


class _Char:
    def __init__(self, name: str):
        self.name = name
        self.stats: dict[str, _Stat] = {}
        self.skills: dict[str, dict] = {}       # name -> {gained: chapter, level: n, cells}
        self.items: dict[str, dict] = {}        # name -> {qty, cells, first}
        self.snapshots = 0
        self.seen = 0
        self.order = 0


def analyze(book: Book) -> dict:
    from .png import blocks_in
    from .statbox import Box
    cfg = settings_for(book)
    vol, cur = set(cfg["volatile"]), set(cfg["currency"])
    fx = load_file(book)
    fine = set(fx["fine"])
    alias = {}
    for canon, names in (fx["characters"] or {}).items():
        alias[str(canon).strip().lower()] = str(canon).strip()
        for n in names if isinstance(names, list) else [names]:
            alias[str(n).strip().lower()] = str(canon).strip()
    chapters_src = load_chapters(book.chapters_dir, book.scene_break, book.interludes_enabled())
    chapters = []
    chars: dict[str, _Char] = {}
    warnings: list[dict] = []
    seen_ids: set[str] = set()
    n_boxes = n_skip = 0
    current = ["(main character)"]

    def canon(name: str) -> str:
        n = (name or "").strip()
        if n.lower() in alias:
            return alias[n.lower()]
        if n and " " not in n and n not in chars:           # "Wren" is "Wren Tolliver" when only one known name fits
            fits = [k for k in chars if k.lower().startswith(n.lower() + " ") or k.lower().endswith(" " + n.lower())]
            if len(fits) == 1:
                return fits[0]
        return n

    def char_of(name: str) -> _Char:
        name = canon(name) or current[0]
        if name not in chars:
            chars[name] = _Char(name)
            chars[name].order = len(chars)
        return chars[name]

    def warn(kind, idx, who, subject, text, find="", nth=0):
        wid = f"{kind}|{idx}|{who}|{subject}"
        n = 2
        base = wid
        while wid in seen_ids:
            wid = f"{base}#{n}"
            n += 1
        seen_ids.add(wid)
        warnings.append({"id": wid, "kind": kind, "chapter": idx, "character": who, "subject": subject, "text": text,
                         "find": find, "nth": nth, "fine": wid in fine})
        return True

    def stat_of(c: _Char, name: str) -> _Stat:
        return c.stats.setdefault(name, _Stat(name))

    for idx, ch in enumerate(chapters_src, 1):
        rel = ""
        if ch.source:
            try:
                rel = ch.source.resolve().relative_to(book.base.resolve()).as_posix()
            except ValueError:
                rel = ch.source.name
        chapters.append({"index": idx, "title": ch.title, "rel": rel})
        touched: dict[tuple, dict] = {}
        finds: dict[str, int] = {}

        def note_cell(c, stat, delta):
            t = touched.setdefault((c.name, stat.name), {"delta": 0.0, "warn": False})
            t["delta"] += delta
            return t

        # manual corrections first: they are what the author says is true at the start of this chapter
        for c in fx["corrections"]:
            if int(c.get("chapter") or 0) != idx:
                continue
            who = char_of(str(c.get("character") or ""))
            if c.get("stat"):
                st = stat_of(who, _stat_name(str(c["stat"])))
                try:
                    v = float(c["value"])
                except (TypeError, ValueError):
                    continue
                before = st.val
                st.val, st.trail = v, [f"{_fmt(v)} (your correction, ch {idx})"]
                t = note_cell(who, st, 0.0 if before is None else v - before)
                t["fixed"] = True
            elif c.get("item"):
                it = who.items.setdefault(str(c["item"]), {"qty": 0, "cells": {}, "first": idx})
                it["qty"] = int(c.get("qty") or 1)
                it["cells"][idx] = {"qty": it["qty"], "fixed": True}
            elif c.get("skill"):
                sk = who.skills.setdefault(str(c["skill"]), {"gained": idx, "level": None, "cells": {}})
                sk["cells"][idx] = {"level": sk["level"], "fixed": True}

        try:
            boxes = blocks_in(ch.body)
        except Exception:  # noqa: BLE001
            boxes = []
        for b in boxes:
            if not isinstance(b, Box) or b.kind not in READ_KINDS:
                continue
            if not b.track:
                n_skip += 1
                continue
            n_boxes += 1
            evs = box_events(b)
            head = evs[0]
            if head["name"]:
                current[0] = canon(head["name"])
            who = char_of(head["name"])
            who.seen += 1
            snapshot = head["snapshot"]
            box_skills: list[str] = []
            had_list = False
            for e in evs[1:]:
                w = e["what"]
                find = e.get("find", "")
                nth = finds.get(find, 0)
                finds[find] = nth + 1
                if w == "stat":
                    st = stat_of(who, e["stat"])
                    key = e["stat"].lower()
                    isvol = key in vol
                    before = st.val
                    frm, delta, total = e.get("frm"), e.get("delta"), e.get("total")
                    if frm is not None:
                        if before is not None and abs(before - frm) > 1e-9 and not isvol:
                            if warn("mismatch", idx, who.name, st.name,
                                    f"{st.name} is said to go from {_fmt(frm)} to {_fmt(total)}, but it was {_fmt(before)} ({'; '.join(st.trail)}).", find, nth):
                                touched.setdefault((who.name, st.name), {"delta": 0.0, "warn": False})["warn"] = True
                        st.val, st.trail = frm, [f"{_fmt(frm)} (ch {idx})"]
                        before = frm
                    if delta is not None:
                        if st.val is not None:
                            st.val += delta
                        st.trail.append(f"{'+' if delta >= 0 else '-'}{_fmt(abs(delta))} (ch {idx})")
                    if total is not None and frm is not None:
                        st.val, st.trail = total, [f"{_fmt(total)} (ch {idx})"]          # "15 -> 20": the sheet itself says what changed
                    elif total is not None:
                        if st.val is not None and abs(st.val - total) > 1e-9 and not isvol and not (key == "level" and total < st.val):
                            if warn("mismatch", idx, who.name, st.name,
                                    f"{st.name} shows {_fmt(total)}, but {' '.join(st.trail)} = {_fmt(st.val)}.", find, nth):
                                touched.setdefault((who.name, st.name), {"delta": 0.0, "warn": False})["warn"] = True
                        st.val, st.trail = total, [f"{_fmt(total)} (ch {idx})"]
                    elif delta is not None and st.val is None:
                        st.trail = [f"{'+' if delta >= 0 else '-'}{_fmt(abs(delta))} (ch {idx})"]
                    if key == "level" and before is not None and st.val is not None and st.val < before - 1e-9:
                        if warn("level_down", idx, who.name, "Level", f"Level goes down from {_fmt(before)} to {_fmt(st.val)}.", find, nth):
                            touched.setdefault((who.name, st.name), {"delta": 0.0, "warn": False})["warn"] = True
                    if key in cur and st.val is not None and st.val < -1e-9:
                        if warn("negative", idx, who.name, st.name, f"{st.name} drops below zero ({_fmt(st.val)}).", find, nth):
                            touched.setdefault((who.name, st.name), {"delta": 0.0, "warn": False})["warn"] = True
                    t = touched.setdefault((who.name, st.name), {"delta": 0.0, "warn": False})
                    t["delta"] += (st.val - before) if (before is not None and st.val is not None) else (delta or 0.0)
                elif w in ("skill_gain", "skill_list"):
                    names = [e["name"]] if w == "skill_gain" else e["names"]
                    for nm in names:
                        sk = who.skills.get(nm)
                        if sk is None:
                            if w == "skill_list" and who.snapshots >= 1:
                                warn("skill_no_gain", idx, who.name, nm, f"Skill {nm} is listed but was never gained.", find, nth)
                            who.skills[nm] = {"gained": idx, "level": None, "cells": {}}
                        who.skills[nm]["cells"].setdefault(idx, {"level": who.skills[nm]["level"], "new": sk is None})
                        box_skills.append(nm)
                    if w == "skill_list":
                        had_list = True
                elif w == "skill_level":
                    nm = box_skills[-1] if box_skills else ""
                    sk = who.skills.get(nm)
                    if sk is not None and e["value"] is not None:
                        if sk["level"] is not None and e["value"] < sk["level"]:
                            warn("level_down", idx, who.name, nm, f"Skill {nm} goes down from level {_fmt(sk['level'])} to {_fmt(e['value'])}.", find, nth)
                        if sk["gained"] == idx and sk["cells"].get(idx, {}).get("new") and e["value"] > 1 and who.seen > 1:
                            warn("skill_no_gain", idx, who.name, nm, f"Skill {nm} appears at level {_fmt(e['value'])} with no earlier gain.", find, nth)
                        sk["level"] = e["value"]
                        sk["cells"][idx] = {"level": e["value"], "new": sk["cells"].get(idx, {}).get("new", False)}
                elif w == "item_gain":
                    it = who.items.setdefault(e["name"], {"qty": 0, "cells": {}, "first": idx})
                    it["qty"] += e["qty"]
                    it["cells"][idx] = {"qty": it["qty"]}
                elif w == "item_use":
                    it = who.items.get(e["name"])
                    if it is None or it["qty"] <= 0:
                        warn("item_no_gain", idx, who.name, e["name"],
                             f"{e['name']} is used or lost, but it was never gained." if it is None else f"{e['name']} is used or lost, but none is left.", find, nth)
                        it = who.items.setdefault(e["name"], {"qty": 0, "cells": {}, "first": idx})
                        it["qty"] = 0
                    elif it["qty"] < e["qty"]:
                        warn("item_no_gain", idx, who.name, e["name"], f"{e['name']}: {e['qty']} used, but only {it['qty']} gained.", find, nth)
                        it["qty"] = 0
                    else:
                        it["qty"] -= e["qty"]
                    it["cells"][idx] = {"qty": it["qty"], "used": True}
                elif w == "inv_list":
                    for nm, q in e["items"]:
                        it = who.items.setdefault(nm, {"qty": 0, "cells": {}, "first": idx})
                        it["qty"] = q
                        it["cells"][idx] = {"qty": q}
            if had_list:
                who.snapshots += 1
        # close the chapter: record where every touched stat ended up
        for (cn, sn), t in touched.items():
            st = chars[cn].stats[sn]
            st.cells[idx] = {"value": st.val, "delta": t["delta"] if abs(t["delta"]) > 1e-9 else None, "warn": t["warn"], "fixed": t.get("fixed", False)}

    out_chars = []
    for c in sorted(chars.values(), key=lambda c: c.order):
        if not (c.stats or c.skills or c.items):
            continue
        stats = [{"stat": s.name, "volatile": s.name.lower() in vol, "cells": {str(k): v for k, v in s.cells.items()}}
                 for s in sorted(c.stats.values(), key=lambda s: (s.name != "Level", s.name.lower() in vol, s.name))]
        skills = [{"name": n, "gained": v["gained"], "level": v["level"], "cells": {str(k): x for k, x in v["cells"].items()}} for n, v in c.skills.items()]
        items = [{"name": n, "qty": v["qty"], "first": v["first"], "cells": {str(k): x for k, x in v["cells"].items()}} for n, v in c.items.items()]
        out_chars.append({"name": c.name, "stats": stats, "skills": skills, "items": items})
    live = [w for w in warnings if not w["fine"]]
    return {"chapters": chapters, "characters": out_chars, "warnings": warnings, "open_warnings": len(live), "boxes": n_boxes,
            "skipped": n_skip, "notes": fx["notes"], "corrections": fx["corrections"], "file": fx, "settings": cfg, "file_name": TRACKER_FILE}
