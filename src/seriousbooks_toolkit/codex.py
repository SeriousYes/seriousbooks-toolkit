"""A codex: a searchable list of the characters, places and other recurring names in your chapters.

It works offline, with no AI. It looks for capitalised names (one to four words), counts them per chapter,
and notes where each first and last appears. You can correct it with an optional ``codex.yaml`` next to
``book.yaml``: add entries, merge spellings with ``aliases``, set a ``type`` or ``notes``, ``ignore`` words
that are not names, and tag story ``events`` by chapter number for the timeline.

    entries:
      - name: Wren Tolliver
        type: character          # character | place | thing | other
        aliases: [Wren]
        notes: Apprentice keeper.
    ignore: [Monday]
    events:
      - chapter: 2
        title: The log is found
        entries: [Wren Tolliver]
        note: Optional.

Nothing here is a guess about meaning: it is counting words. Check the list and fix what it got wrong.
"""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

import yaml

from .config import Book, ConfigError
from .convert import Chapter, load_chapters

CODEX_FILE = "codex.yaml"
TYPES = ("character", "place", "thing", "other")

STOP = set("""a about above after again against all also although always am an and another any anyone anything are around as at
away back be because been before being below between both but by can could did do does done down during each either else enough
even ever every everyone everything few for from further get gets got had has have having he her here hers herself him himself his
how however i if in into is it its itself just last let like little long many may maybe me might mine more most much must my myself
near never next no nobody none nor not nothing now of off often oh ok okay on once one only onto or other others otherwise our ours
ourselves out over own perhaps please quite rather really said same shall she should since so some somebody someone something
sometimes soon still such than that the their theirs them themselves then there therefore these they this those though through
thus to together too toward towards under until up upon us very was we well were what whatever when whenever where whether which
while who whom whose why will with within without would yes yet you your yours yourself yourselves
mr mrs ms dr sir madam miss lord lady chapter part
monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october
november december
first second third fourth fifth
""".split())
TITLES = {"mr", "mrs", "ms", "dr", "sir", "madam", "miss", "lord", "lady", "captain", "professor"}
PLACE_WORDS = {"bay", "harbor", "harbour", "lake", "river", "city", "town", "village", "mountain", "mountains", "hills", "hill",
               "forest", "woods", "keep", "castle", "island", "isle", "road", "street", "lane", "inn", "tavern", "tower", "light",
               "lighthouse", "sea", "ocean", "valley", "bridge", "port", "cove", "cliffs", "marsh", "desert", "kingdom", "empire",
               "square", "market", "temple", "cave", "caves", "fort", "gate", "hall", "point", "spit", "channel", "reach", "shoals"}
PLACE_PREP = re.compile(r"\b(?:in|at|to|from|near|into|toward|towards|across|beyond|outside|inside|through|reached|entered|left)\s+(?:the\s+)?$", re.I)
SPEECH = re.compile(r"^\W{0,3}\s*(?:said|asked|replied|whispered|shouted|called|muttered|answered|cried|laughed|sighed|nodded|smiled|"
                    r"frowned|thought|knew|felt|saw|turned|looked|stood|walked|ran|grinned|stopped|spoke|tilted|decided|wondered)\b", re.I)

# one to four capitalised words (letters, ' and - inside), optionally joined by 'of' / 'the' / 'de'; an optional title in front
_W = r"[A-Z][A-Za-z\u00c0-\u024f]*(?:['\u2019\-][A-Za-z\u00c0-\u024f]+)*"
NAME_RE = re.compile(rf"(?:\b(?:Mr|Mrs|Ms|Dr|Sir|Lord|Lady|Captain|Professor)\.?\s+)?\b{_W}(?:\s+(?:(?:of|the|de|von|van)\s+)?{_W}){{0,3}}")
_STRIP_BOX = re.compile(r'<div class="sbx sbx-[^"]*"[^>]*>.*?</div>', re.S)


def _plain(html_body: str) -> str:
    import html as _h
    t = re.sub(r"</(?:p|div|li|h\d|blockquote)>", "\n", html_body)
    t = re.sub(r"<[^>]+>", " ", t)
    t = _h.unescape(t).replace("\u00a0", " ")
    return re.sub(r"[ \t]+", " ", t)


def chapter_texts(book: Book) -> list[dict]:
    """[{index, title, rel, text}] with LitRPG stat boxes left out (their labels are not names)."""
    out = []
    for i, ch in enumerate(load_chapters(book.chapters_dir, book.scene_break, book.interludes_enabled()), 1):
        rel = ""
        if ch.source:
            try:
                rel = ch.source.resolve().relative_to(book.base.resolve()).as_posix()
            except ValueError:
                rel = ch.source.name
        out.append({"index": i, "title": ch.title, "rel": rel, "text": _plain(_STRIP_BOX.sub(" ", ch.body))})
    return out


def _at_sentence_start(text: str, pos: int) -> bool:
    i = pos - 1
    while i >= 0 and text[i] in " \t\"'\u201c\u2018([*_":
        i -= 1
    return i < 0 or text[i] in ".!?\u2026:\n"


# pronouns and their contractions ("I'm", "It's", "We've") and sentence-start function words never belong in a name
_APOS = "['\u2019]"
_CONTRACTION = re.compile(rf"^(?:i|you|he|she|it|we|they|that|there|here|who|what|let){_APOS}(?:m|d|ll|ve|re|s)$", re.I)
_POSSESSIVE = re.compile(rf"{_APOS}s$", re.I)


def _is_edge_word(tok: str) -> bool:
    """A word that may not start or end a name: a stop word, a title, or a contraction like I'm."""
    t = tok.lower().replace("\u2019", "'")
    return t in STOP or t in TITLES or bool(_CONTRACTION.match(t)) or t in ("i'm", "i'd", "i'll", "i've")


def _strip_possessive(tok: str) -> str:
    """"Mira's" -> "Mira". A name that merely ends in s (no apostrophe) is left alone."""
    core = _POSSESSIVE.sub("", tok)
    return core if len(core) >= 2 else tok


def _clean_tokens(m: str) -> list[str]:
    toks = re.sub(r"\.", "", m).split()
    while toks and _is_edge_word(toks[0]):
        toks = toks[1:]
    while toks and toks[0].lower() in STOP:
        toks = toks[1:]
    while toks and _is_edge_word(toks[-1]):
        toks = toks[:-1]
    if toks:
        toks[-1] = _strip_possessive(toks[-1])
        toks[0] = _strip_possessive(toks[0]) if len(toks) == 1 else toks[0]
    return toks


def find_candidates(chapters: list[dict], min_mentions: int = 2) -> dict[str, dict]:
    """name -> {count, mid, chapters{index: n}, before[], after[]} using capitalisation, sentence position and stop words."""
    cand: dict[str, dict] = {}
    all_text = "\n".join(c["text"] for c in chapters)
    for c in chapters:
        text = c["text"]
        for m in NAME_RE.finditer(text):
            toks = _clean_tokens(m.group(0))
            if not toks:
                continue
            name = " ".join(toks)
            start_dropped = len(toks) < len(m.group(0).split())
            at_start = _at_sentence_start(text, m.start()) and not start_dropped
            d = cand.setdefault(name, {"count": 0, "mid": 0, "chapters": {}, "before": [], "after": []})
            d["count"] += 1
            d["mid"] += 0 if at_start else 1
            d["chapters"][c["index"]] = d["chapters"].get(c["index"], 0) + 1
            if len(d["before"]) < 40:
                d["before"].append(text[max(0, m.start() - 24):m.start()])
                d["after"].append(text[m.end():m.end() + 24])
    keep: dict[str, dict] = {}
    for name, d in cand.items():
        words = name.split()
        if len(words) == 1:
            if len(name) < 3 or name.lower() in STOP:
                continue
            lower = len(re.findall(rf"(?<![A-Za-z]){re.escape(name.lower())}(?![A-Za-z])", all_text))
            if d["count"] < min_mentions or d["mid"] < 1 or lower > 0.25 * d["count"]:
                continue
            if d["mid"] < 2 and d["count"] < 3:
                continue
        else:
            if d["count"] < min_mentions:
                continue
        keep[name] = d
    return keep


def _guess_type(name: str, d: dict) -> str:
    last = name.split()[-1].lower()
    if last in PLACE_WORDS:
        return "place"
    places = sum(1 for b in d["before"] if PLACE_PREP.search(b))
    people = sum(1 for a in d["after"] if SPEECH.match(a)) + sum(1 for b in d["before"] if re.search(r"\b(?:Mr|Mrs|Ms|Dr|Sir|Lady|Lord)\.?\s*$", b))
    if places >= max(2, 0.4 * len(d["before"])) and places > people:
        return "place"
    if people >= 1:
        return "character"
    return "other"


def _slug(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip())


# ---- the optional codex.yaml ---------------------------------------------------------------------------------
def codex_path(book: Book) -> Path:
    return book.base / CODEX_FILE


def load_codex(book: Book) -> dict:
    p = codex_path(book)
    data: dict = {}
    if p.is_file():
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as e:
            raise ConfigError(f"{CODEX_FILE} is not valid YAML: {e}") from e
        if not isinstance(data, dict):
            raise ConfigError(f"{CODEX_FILE} must be a mapping with entries:, ignore: and events:")
    data.setdefault("entries", [])
    data.setdefault("ignore", [])
    data.setdefault("events", [])
    for key, kind in (("entries", list), ("ignore", list), ("events", list)):
        if not isinstance(data[key], kind):
            raise ConfigError(f"{CODEX_FILE}: {key} must be a list")
    clean = []
    for e in data["entries"]:
        if isinstance(e, str):
            e = {"name": e}
        if not isinstance(e, dict) or not str(e.get("name") or "").strip():
            raise ConfigError(f"{CODEX_FILE}: every entry needs a name")
        t = str(e.get("type") or "").strip().lower()
        if t and t not in TYPES:
            raise ConfigError(f"{CODEX_FILE}: type of {e['name']!r} must be one of {', '.join(TYPES)}")
        al = e.get("aliases") or []
        if isinstance(al, str):
            al = [a.strip() for a in al.split(",") if a.strip()]
        clean.append({"name": _slug(str(e["name"])), "type": t, "aliases": [_slug(str(a)) for a in al if str(a).strip()],
                      "notes": str(e.get("notes") or "").strip()})
    data["entries"] = clean
    data["ignore"] = [_slug(str(x)) for x in data["ignore"] if str(x).strip()]
    return data


def save_codex(book: Book, data: dict) -> Path:
    p = codex_path(book)
    out = {"entries": [{k: v for k, v in e.items() if v not in ("", [], None)} for e in data.get("entries", [])],
           "ignore": sorted(set(data.get("ignore", [])), key=str.lower),
           "events": data.get("events", [])}
    if p.is_file():
        (book.base / (CODEX_FILE + ".bak")).write_bytes(p.read_bytes())
    p.write_text("# Codex corrections. See the README (Codex). Safe to edit by hand.\n" + yaml.safe_dump(out, sort_keys=False, allow_unicode=True),
                 encoding="utf-8")
    return p


# ---- scanning ----------------------------------------------------------------------------------------------------
def _pattern(names: list[str]) -> re.Pattern:
    names = sorted({n for n in names if n}, key=len, reverse=True)
    flags = 0 if all(n[:1].isupper() for n in names) else re.I
    return re.compile(r"(?<![A-Za-z\u00c0-\u024f])(?:" + "|".join(re.escape(n) for n in names) + r")(?![A-Za-z\u00c0-\u024f])", flags)


def scan(book: Book, min_mentions: int = 2) -> dict:
    """The whole codex: entries (with per-chapter counts), chapters, events and the timeline."""
    chapters = chapter_texts(book)
    conf = load_codex(book)
    ignored = {x.lower() for x in conf["ignore"]}
    cand = find_candidates(chapters, min_mentions)
    entries: dict[str, dict] = {}
    for name, d in cand.items():
        if name.lower() in ignored:
            continue
        entries[name] = {"name": name, "type": _guess_type(name, d), "aliases": [], "notes": "", "source": "found"}
    # a lone word that is the first or last word of exactly one longer name is that name ("Hobb" -> "Old Hobb")
    for name in [n for n in entries if " " not in n]:
        owners = [o for o in entries if " " in o and name in (o.split()[0], o.split()[-1])]
        if len(owners) == 1 and entries[name]["type"] != "place":
            entries[owners[0]]["aliases"].append(name)
            del entries[name]
    # the author's corrections win
    for e in conf["entries"]:
        base = entries.pop(e["name"], None) or {"name": e["name"], "type": "other", "aliases": [], "notes": "", "source": "codex.yaml"}
        auto = [e["name"][4:]] if e["name"].lower().startswith("the ") and len(e["name"]) > 7 else []   # "The Gull-Queen" also answers to "Gull-Queen"
        for a in e["aliases"] + auto:               # an alias that was found on its own is merged in
            entries.pop(a, None)
        base.update({"name": e["name"], "aliases": sorted(set(base["aliases"]) | set(e["aliases"]) | set(auto) - {e["name"]}),
                     "notes": e["notes"] or base["notes"], "source": "codex.yaml" if base["source"] == "codex.yaml" else "found + codex.yaml"})
        if e["type"]:
            base["type"] = e["type"]
        entries[e["name"]] = base
    n_chapters = len(chapters)
    for ent in entries.values():
        pat = _pattern([ent["name"]] + ent["aliases"])
        per = {}
        for c in chapters:
            n = len(pat.findall(c["text"]))
            if n:
                per[c["index"]] = n
        ent["chapters"] = per
        ent["count"] = sum(per.values())
        ent["first"] = min(per) if per else 0
        ent["last"] = max(per) if per else 0
        ent["spread"] = len(per)
    rows = [e for e in entries.values() if e["count"] or e["source"] != "found"]
    rows.sort(key=lambda e: (-e["count"], e["name"].lower()))
    return {"entries": rows, "chapters": [{"index": c["index"], "title": c["title"], "rel": c["rel"]} for c in chapters],
            "ignored": conf["ignore"], "events": conf["events"], "n_chapters": n_chapters,
            "has_file": codex_path(book).is_file(), "timeline": timeline({"entries": rows, "chapters": chapters, "events": conf["events"]})}


def timeline(c: dict) -> list[dict]:
    """Per chapter: entries that appear for the first time, the author's events, and the busiest names."""
    debut: dict[int, list[str]] = {}
    busy: dict[int, list[tuple[int, str]]] = {}
    for e in c["entries"]:
        if e.get("first"):
            debut.setdefault(e["first"], []).append(e["name"])
        for ch, n in e.get("chapters", {}).items():
            busy.setdefault(int(ch), []).append((n, e["name"]))
    events: dict[int, list[dict]] = {}
    for ev in c.get("events") or []:
        try:
            events.setdefault(int(ev.get("chapter")), []).append(
                {"title": str(ev.get("title") or ""), "note": str(ev.get("note") or ""), "entries": list(ev.get("entries") or [])})
        except (TypeError, ValueError):
            continue
    out = []
    for ch in c["chapters"]:
        i = ch["index"]
        out.append({"index": i, "title": ch["title"], "debuts": sorted(debut.get(i, []), key=str.lower), "events": events.get(i, []),
                    "busiest": [n for _, n in sorted(busy.get(i, []), key=lambda t: (-t[0], t[1].lower()))[:5]]})
    return out


def mentions(book: Book, name: str, per_chapter: int = 3, width: int = 70) -> dict:
    """Every chapter that mentions an entry, with up to `per_chapter` snippets each."""
    data = scan(book)
    ent = next((e for e in data["entries"] if e["name"].lower() == name.lower()), None)
    if not ent:
        raise ConfigError(f"No codex entry called {name!r}.")
    pat = _pattern([ent["name"]] + ent["aliases"])
    out = []
    for c in chapter_texts(book):
        text = c["text"]
        ms = list(pat.finditer(text))
        if not ms:
            continue
        snips = []
        for m in ms[:per_chapter]:
            a, b = max(0, m.start() - width), min(len(text), m.end() + width)
            while a and a < m.start() and not text[a - 1].isspace():      # start and end on whole words
                a += 1
            while b < len(text) and b > m.end() and not text[b].isspace():
                b -= 1
            s = re.sub(r"\s+", " ", text[a:b]).strip()
            snips.append(("\u2026" if a else "") + s + ("\u2026" if b < len(text) else ""))
        out.append({"index": c["index"], "title": c["title"], "rel": c["rel"], "count": len(ms), "snippets": snips})
    return {"entry": ent, "mentions": out}


def search(data: dict, query: str = "", kind: str = "") -> list[dict]:
    q = (query or "").strip().lower()
    rows = []
    for e in data["entries"]:
        if kind and e["type"] != kind:
            continue
        hay = " ".join([e["name"], *e["aliases"], e["notes"]]).lower()
        if q and q not in hay:
            continue
        rows.append(e)
    return rows


# ---- editing (what the GUI buttons do) ------------------------------------------------------------------------
def update_entry(book: Book, name: str, *, type: str | None = None, aliases: list[str] | None = None, notes: str | None = None,
                 new_name: str | None = None) -> None:
    data = load_codex(book)
    ent = next((e for e in data["entries"] if e["name"].lower() == name.lower()), None)
    if ent is None:
        ent = {"name": name, "type": "", "aliases": [], "notes": ""}
        data["entries"].append(ent)
    if type is not None:
        if type and type not in TYPES:
            raise ConfigError(f"type must be one of {', '.join(TYPES)}")
        ent["type"] = type
    if aliases is not None:
        ent["aliases"] = [_slug(a) for a in aliases if a.strip()]
    if notes is not None:
        ent["notes"] = notes.strip()
    if new_name and _slug(new_name) and _slug(new_name) != ent["name"]:
        target = next((x for x in data["entries"] if x is not ent and x["name"].lower() == _slug(new_name).lower()), None)
        if target is not None:                  # renaming onto an entry that already exists: the two become one
            data["entries"].remove(ent)
            target["aliases"] = sorted(set(target["aliases"]) | set(ent["aliases"]) | {ent["name"]} - {target["name"]})
            target["notes"] = target["notes"] or ent["notes"]
            target["type"] = target["type"] or ent["type"]
        else:
            ent["name"] = _slug(new_name)
    save_codex(book, data)


def ignore_name(book: Book, name: str, undo: bool = False) -> None:
    data = load_codex(book)
    low = name.lower()
    data["ignore"] = [x for x in data["ignore"] if x.lower() != low]
    if not undo:
        data["ignore"].append(name)
        data["entries"] = [e for e in data["entries"] if e["name"].lower() != low]
    save_codex(book, data)


def merge_into(book: Book, source: str, target: str) -> None:
    """Make `source` an alias of `target` (so the two are counted together)."""
    if source.lower() == target.lower():
        raise ConfigError("Pick two different entries to merge.")
    data = load_codex(book)
    ent = next((e for e in data["entries"] if e["name"].lower() == target.lower()), None)
    if ent is None:
        ent = {"name": target, "type": "", "aliases": [], "notes": ""}
        data["entries"].append(ent)
    if source.lower() not in {a.lower() for a in ent["aliases"]}:
        ent["aliases"].append(source)
    data["entries"] = [e for e in data["entries"] if e["name"].lower() != source.lower()]
    save_codex(book, data)


def add_event(book: Book, chapter: int, title: str, note: str = "", entries: list[str] | None = None) -> None:
    if not str(title).strip():
        raise ConfigError("Give the event a short title.")
    data = load_codex(book)
    ev = {"chapter": int(chapter), "title": title.strip()}
    if note.strip():
        ev["note"] = note.strip()
    if entries:
        ev["entries"] = list(entries)
    data["events"].append(ev)
    data["events"].sort(key=lambda e: int(e.get("chapter") or 0))
    save_codex(book, data)


def delete_event(book: Book, index: int) -> None:
    data = load_codex(book)
    if not 0 <= index < len(data["events"]):
        raise ConfigError("That event is no longer in codex.yaml.")
    del data["events"][index]
    save_codex(book, data)


# ---- importing the (optional) Grok series bible ------------------------------------------------------------------
def bible_candidates(book: Book) -> list[dict]:
    """Characters and places from `output/grok-bible.md` (if you ran the Grok series bible draft) and from the
    book's own `dramatis_personae:` list. Nothing is read from the network."""
    found: list[dict] = []
    f = book.base / "output" / "grok-bible.md"
    if f.is_file():
        section = ""
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("## "):
                section = line[3:].strip().lower()
                continue
            m = re.match(r"^- \*\*(.+?)\*\*(?: \(([^)]*)\))?:\s*(.*)$", line)
            if m and section in ("characters", "places"):
                found.append({"name": m.group(1).strip(), "type": "character" if section == "characters" else "place",
                              "notes": (m.group(3) or "").split(" Relationships:")[0].strip(), "from": "Grok series bible"})
    for p in book.data.get("dramatis_personae") or []:
        if isinstance(p, dict) and p.get("name"):
            found.append({"name": str(p["name"]).strip(), "type": "character", "notes": str(p.get("description") or "").strip(),
                          "from": "dramatis_personae"})
    seen, out = set(), []
    for e in found:
        if e["name"].lower() not in seen:
            seen.add(e["name"].lower())
            out.append(e)
    return out


def import_bible(book: Book) -> int:
    """Add the series-bible characters and places to codex.yaml (never replaces what you already wrote). Returns how many were new."""
    data = load_codex(book)
    have = {e["name"].lower() for e in data["entries"]} | {a.lower() for e in data["entries"] for a in e["aliases"]}
    added = 0
    for c in bible_candidates(book):
        if c["name"].lower() in have:
            continue
        data["entries"].append({"name": c["name"], "type": c["type"], "aliases": [], "notes": c["notes"]})
        have.add(c["name"].lower())
        added += 1
    if added:
        save_codex(book, data)
    return added


# ---- exports -------------------------------------------------------------------------------------------------------
def to_markdown(book: Book, data: dict) -> str:
    out = [f"# Codex: {book.title}", "", f"{len(data['entries'])} names across {data['n_chapters']} chapters. "
           "Made by counting capitalised names, so check it. Fix mistakes in codex.yaml.", ""]
    for kind in TYPES:
        rows = [e for e in data["entries"] if e["type"] == kind]
        if not rows:
            continue
        out += [f"## {kind.title()}s" if kind != "other" else "## Other names", ""]
        for e in rows:
            al = f" (also: {', '.join(e['aliases'])})" if e["aliases"] else ""
            span = f"chapters {e['first']}\u2013{e['last']}" if e["first"] != e["last"] else f"chapter {e['first']}"
            out.append(f"- **{e['name']}**{al}: {e['count']} mentions in {e['spread']} chapter(s), {span}." + (f" {e['notes']}" if e["notes"] else ""))
        out.append("")
    out += ["## Timeline", ""]
    for t in data["timeline"]:
        bits = []
        if t["debuts"]:
            bits.append("first appears: " + ", ".join(t["debuts"]))
        bits += [f"event: {ev['title']}" for ev in t["events"]]
        out.append(f"{t['index']}. {t['title']}" + (" \u2014 " + "; ".join(bits) if bits else ""))
    return "\n".join(out) + "\n"


def to_csv(data: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["name", "type", "aliases", "mentions", "chapters", "first", "last", "notes"])
    for e in data["entries"]:
        w.writerow([e["name"], e["type"], "; ".join(e["aliases"]), e["count"], e["spread"], e["first"], e["last"], e["notes"]])
    return buf.getvalue()


def write_exports(book: Book, out_dir: Path | None = None, data: dict | None = None) -> list[Path]:
    data = data or scan(book)
    d = out_dir or (book.base / "output")
    d.mkdir(parents=True, exist_ok=True)
    md, cs = d / "codex.md", d / "codex.csv"
    md.write_text(to_markdown(book, data), encoding="utf-8")
    cs.write_text(to_csv(data), encoding="utf-8", newline="")
    return [md, cs]


# ---- renaming a name in the chapters -------------------------------------------------------------------------------
def _rename_pattern(old: str, case_sensitive: bool) -> re.Pattern:
    return re.compile(r"(?<![A-Za-z\u00c0-\u024f])" + re.escape(old) + r"(?![A-Za-z\u00c0-\u024f])", 0 if case_sensitive else re.I)


def _match_case(found: str, new: str, old: str) -> str:
    """Keep the capitalisation the author used: ALL CAPS stays all caps, lower case stays lower case."""
    if found == old:
        return new
    if found.isupper() and len(found) > 1:
        return new.upper()
    if found.islower():
        return new.lower()
    if found[:1].islower() and new[:1].isupper():
        return new[:1].lower() + new[1:]
    return new


def _context(text: str, a: int, b: int, width: int = 45) -> str:
    s, e = max(0, a - width), min(len(text), b + width)
    while 0 < s < a and not text[s - 1].isspace():
        s += 1
    while b < e < len(text) and not text[e].isspace():
        e -= 1
    seg = re.sub(r"\s+", " ", text[s:e]).strip()
    return ("\u2026" if s > 0 else "") + seg + ("\u2026" if e < len(text) else "")


def rename_preview(book: Book, old: str, new: str, *, case_sensitive: bool = True) -> dict:
    """Every place `old` appears in the chapter files, with what it would become. Nothing is changed."""
    from .wordcount import book_files
    old, new = _slug(old), _slug(new)
    if not old or not new:
        raise ConfigError("Give the current name and the new name.")
    if old == new:
        raise ConfigError("The new name is the same as the current one.")
    pat = _rename_pattern(old, case_sensitive)
    chapters = []
    for i, f in enumerate(book_files(book), 1):
        rel = f.resolve().relative_to(book.base.resolve()).as_posix()
        editable = f.suffix.lower() in (".md", ".txt", ".markdown")
        if not editable:
            chapters.append({"index": i, "rel": rel, "file": f.name, "editable": False, "count": 0, "matches": []})
            continue
        text = f.read_text(encoding="utf-8")
        ms = [{"before": _context(text, m.start(), m.end()), "found": m.group(0), "becomes": _match_case(m.group(0), new, old)} for m in pat.finditer(text)]
        if ms:
            chapters.append({"index": i, "rel": rel, "file": f.name, "editable": True, "count": len(ms), "matches": ms[:60]})
    return {"old": old, "new": new, "chapters": chapters, "total": sum(c["count"] for c in chapters)}


def rename_apply(book: Book, old: str, new: str, *, rels: list[str] | None = None, case_sensitive: bool = True,
                 keep_old_alias: bool = True, confirm: bool = False) -> dict:
    """Replace `old` with `new` in the chosen chapter files (all when `rels` is None) and update the codex entry.
    Nothing happens unless `confirm` is True. Each changed chapter is backed up to output/.chapter-backups first."""
    from .chapter_edit import backup_chapter, resolve_chapter
    if not confirm:
        raise ConfigError("Renaming changes your chapter files. Look at the preview first and confirm.")
    prev = rename_preview(book, old, new, case_sensitive=case_sensitive)
    old, new = prev["old"], prev["new"]
    pat = _rename_pattern(old, case_sensitive)
    want = None if rels is None else {r.replace("\\", "/") for r in rels}
    changed = []
    for c in prev["chapters"]:
        if not c["editable"] or (want is not None and c["rel"] not in want) or not c["count"]:
            continue
        path = resolve_chapter(book, c["rel"])
        text = path.read_text(encoding="utf-8")
        new_text, n = pat.subn(lambda m: _match_case(m.group(0), new, old), text)
        if n:
            backup_chapter(book, path)
            path.write_text(new_text, encoding="utf-8")
            changed.append({"rel": c["rel"], "count": n})
    # the codex entry: the new name, with the old one kept as an alias unless the author unticked that
    data = load_codex(book)
    ent = next((e for e in data["entries"] if e["name"].lower() == old.lower()), None)
    if ent is None:
        ent = {"name": old, "type": "", "aliases": [], "notes": ""}
        data["entries"].append(ent)
    other = next((e for e in data["entries"] if e is not ent and e["name"].lower() == new.lower()), None)
    if other is not None:                     # the new name already has its own entry: merge into it
        data["entries"].remove(ent)
        ent = other
    ent["name"] = new
    aliases = [a for a in ent["aliases"] if a.lower() != new.lower()]
    if keep_old_alias and old.lower() != new.lower() and old.lower() not in {a.lower() for a in aliases}:
        aliases.append(old)
    ent["aliases"] = aliases
    save_codex(book, data)
    return {"changed": changed, "total": sum(c["count"] for c in changed), "name": new, "old": old}


# ---- dramatis personae from the codex ------------------------------------------------------------------------------
def _dramatis_state(book: Book) -> dict:
    """Where the dramatis personae lives: {kind: file|config|none, path, rel}."""
    from . import matter
    info = matter.describe(book).get("dramatis_personae") or {}
    rel = info.get("path") or ""
    kind = info.get("kind")
    if kind == "file" and rel and (book.base / rel).is_file():
        return {"kind": "file", "rel": rel, "editable": bool(info.get("editable"))}
    if kind == "config":
        return {"kind": "config", "rel": ""}
    return {"kind": "none", "rel": ""}


def dramatis_candidates(book: Book, sort: str = "first") -> dict:
    data = scan(book)
    rows = [e for e in data["entries"]]
    if sort == "alpha":
        rows.sort(key=lambda e: e["name"].lower().removeprefix("the "))
    else:
        rows.sort(key=lambda e: (e["first"] or 10 ** 6, e["name"].lower()))
    st = _dramatis_state(book)
    listed = ""
    if st["kind"] == "file":
        listed = (book.base / st["rel"]).read_text(encoding="utf-8")
    elif st["kind"] == "config":
        items = (book.spec("dramatis_personae") or {}).get("items") or []
        listed = "\n".join(x if isinstance(x, str) else f"{x.get('name', '')}: {x.get('description', '')}" for x in items)
    out = []
    for e in rows:
        names = [e["name"]] + list(e["aliases"])
        already = any(re.search(r"(?<![A-Za-z\u00c0-\u024f])" + re.escape(n) + r"(?![A-Za-z\u00c0-\u024f])", listed, re.I) for n in names if n)
        out.append({"name": e["name"], "type": e["type"], "notes": e["notes"], "first": e["first"], "count": e["count"],
                    "default": e["type"] == "character" and not already, "already": already})
    return {"entries": out, "existing": st, "sort": sort}


def _entry_line(e: dict) -> str:
    return f"**{e['name']}**" + (f": {e['notes']}" if e.get("notes") else "")


def dramatis_build(book: Book, names: list[str], sort: str = "first") -> dict:
    """Create the dramatis personae file from the chosen codex entries, or add the missing ones to the existing file.
    Existing text is never overwritten (a backup is kept before anything is appended)."""
    from . import matter
    from .chapter_edit import backup_chapter
    cand = dramatis_candidates(book, sort)
    want = {n.lower() for n in names}
    chosen = [e for e in cand["entries"] if e["name"].lower() in want and not e["already"]]
    if not chosen:
        raise ConfigError("Tick at least one name to include.")
    st = cand["existing"]
    if st["kind"] == "file":
        if not st["editable"]:
            raise ConfigError(f"{st['rel']} is not a text file, so names cannot be added to it here.")
        path = book.base / st["rel"]
        missing = chosen
        if not missing:
            return {"rel": st["rel"], "added": 0, "created": False}
        backup_chapter(book, path)
        text = path.read_text(encoding="utf-8")
        add = "\n\n".join(_entry_line(e) for e in missing)
        path.write_text(text.rstrip("\n") + "\n\n" + add + "\n", encoding="utf-8")
        return {"rel": st["rel"], "added": len(missing), "created": False}
    # no file yet: write one holding what the page shows today (if the page is generated from book.yaml) plus the chosen names
    folder = book.base / "back"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "dramatis-personae.md"
    if target.exists():
        raise ConfigError("back/dramatis-personae.md already exists; use Edit on it, or name it in book.yaml (sections.dramatis_personae.file).")
    parts = []
    if st["kind"] == "config":
        cur = matter.default_text(book, "dramatis_personae").strip()
        if cur:
            parts.append(cur)
    parts.append("\n\n".join(_entry_line(e) for e in chosen))
    target.write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    from .gui import read_settings, write_settings
    data = read_settings(book.base)
    secs = data.get("sections")
    secs = dict(secs) if isinstance(secs, dict) else {}
    cur = secs.get("dramatis_personae")
    cur = dict(cur) if isinstance(cur, dict) else {}
    cur["file"] = "back/dramatis-personae.md"
    cur["enabled"] = True                     # turn the page on
    secs["dramatis_personae"] = cur
    data["sections"] = secs
    write_settings(book.base, data)
    return {"rel": "back/dramatis-personae.md", "added": len(chosen), "created": True}
