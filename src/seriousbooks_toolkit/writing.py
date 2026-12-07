"""Writing checks: simple, offline counting that points at habits worth a second look. No AI.

Checks, per chapter (LitRPG boxes and story blocks are left out):

* **repeat**  - the same word, or the same three-word phrase, used again within a few words.
* **ly**      - many -ly adverbs.
* **filler**  - filler words such as just, really, very, suddenly, that (the list is yours to change).
* **long**    - very long sentences.
* **opener**  - several sentences in a row that start with the same word.
* **tags**    - dialogue tags: how often you use colourful verbs ("hissed") instead of said/asked.

These are habits, not mistakes. Use **Mark as fine** on anything you did on purpose (it is remembered in
``writing-ignore.yaml`` next to ``book.yaml``). Thresholds live under ``writing_checks:`` in ``book.yaml`` or, for
every book at once, in the master folder's ``defaults.yaml``.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from .codex import STOP
from .config import Book, ConfigError
from .convert import load_chapters

IGNORE_FILE = "writing-ignore.yaml"
KINDS = {
    "repeat": "Repeated words and phrases",
    "ly": "-ly adverbs",
    "filler": "Filler words",
    "long": "Very long sentences",
    "opener": "Repeated sentence openers",
    "tags": "Dialogue tags",
}
DEFAULTS = {
    "repeat_window": 25,          # same word again within this many words (0 = off)
    "repeat_phrase_window": 150,  # same three-word phrase again within this many words (0 = off)
    "repeat_min_letters": 5,      # shortest word counted for repeats
    "repeat_skip": [],            # extra words never counted as repeats
    "ly_per_1000": 10,            # -ly adverbs per 1,000 words before a chapter is flagged (0 = off)
    "filler_per_1000": 3,         # filler uses per 1,000 words before a word is flagged (0 = off)
    "filler_words": ["just", "really", "very", "quite", "rather", "actually", "basically", "suddenly",
                     "literally", "simply", "totally", "completely", "definitely", "that=12"],
    "long_sentence_words": 40,    # a sentence longer than this is flagged (0 = off)
    "opener_run": 3,              # this many sentences in a row starting with the same word (0 = off)
    "fancy_tag_percent": 40,      # share of dialogue tags that are not said/asked before the chapter is flagged (0 = off)
    "fancy_tag_min": 4,           # ... and at least this many fancy tags
}
LIST_KEYS = {"repeat_skip", "filler_words"}

NOT_ADVERBS = set("""family only early lonely belly july supply reply apply ally bully fly rely jelly silly holy ugly lovely friendly
lively deadly likely unlikely elderly costly curly daily weekly monthly yearly hourly nightly orderly cowardly motherly fatherly
sisterly brotherly neighborly neighbourly lowly kindly worldly timely oily bubbly wobbly gravelly hilly chilly woolly scaly
sly dolly folly rally tally ugly italy emily sally molly billy willy holly lily reilly kelly shelly anomaly assembly butterfly
dragonfly firefly multiply imply comply homily melancholy monopoly panoply ably""".split())
PLAIN_TAGS = {"said", "says", "asked", "asks", "ask"}
NEUTRAL_TAGS = {"replied", "answered", "added", "continued", "responded"}
FANCY_TAGS = set("""whispered shouted muttered hissed growled snapped barked retorted exclaimed murmured breathed cried sighed snarled
mumbled declared announced stammered drawled bellowed boomed quipped chuckled laughed gasped sneered scoffed protested demanded
pleaded whined croaked purred roared yelled screamed shrieked sobbed wailed grunted groaned spat panted bit smirked grinned
interjected opined stated proclaimed intoned warned cautioned insisted urged begged conceded admitted mused wondered observed
remarked noted ventured offered queried inquired huffed grumbled sniffed squeaked cooed crooned thundered""".split())
_BOX = re.compile(r'<div class="(?:sbx|sbs|letter)[^"]*"[^>]*>.*?</div>', re.S)
_WORD = re.compile(r"[A-Za-z\u00c0-\u024f]+(?:['\u2019][A-Za-z]+)*")
_ABBR = re.compile(r"\b(?:Mr|Mrs|Ms|Dr|St|Sr|Jr|Prof|Capt|Mt|vs|etc|No)\.")
_SENT_END = re.compile(r"(?<=[.!?\u2026])[\"'\u201d\u2019)]*\s+(?=[\"'\u201c\u2018(]?[A-Z])")
_QUOTE = "\"\u201c\u201d"


# ---------------- settings ----------------

def settings_for(book: Book) -> dict:
    """Built-in defaults, then the master folder, then this book (book.data already holds the merged result)."""
    raw = (book.data or {}).get("writing_checks") or {}
    if not isinstance(raw, dict):
        raise ConfigError("writing_checks: must be a mapping, for example writing_checks: {long_sentence_words: 35}")
    out = {k: (list(v) if isinstance(v, list) else v) for k, v in DEFAULTS.items()}
    for k, v in raw.items():
        if k not in DEFAULTS:
            raise ConfigError(f"writing_checks.{k} is not a setting. Settings are: {', '.join(DEFAULTS)}.")
        if k in LIST_KEYS:
            if isinstance(v, str):
                v = [x.strip() for x in re.split(r"[,\n]", v) if x.strip()]
            if not isinstance(v, list):
                raise ConfigError(f"writing_checks.{k} must be a list of words")
            out[k] = [str(x).strip().lower() for x in v if str(x).strip()]
        else:
            try:
                n = float(v)
            except (TypeError, ValueError) as e:
                raise ConfigError(f"writing_checks.{k} must be a number, got {v!r}") from e
            if n < 0:
                raise ConfigError(f"writing_checks.{k} cannot be negative (use 0 to turn that check off)")
            out[k] = int(n) if n == int(n) else n
    return out


def _filler_table(words: list[str], default_rate: float) -> list[tuple[str, float]]:
    rows = []
    for w in words:
        word, _, rate = w.partition("=")
        word = word.strip().lower()
        if not word:
            continue
        try:
            r = float(rate) if rate.strip() else default_rate
        except ValueError as e:
            raise ConfigError(f"filler word {w!r}: after = put a number, like that=12") from e
        rows.append((word, r))
    return rows


# ---------------- reading the chapters ----------------

def chapter_plain(book: Book) -> list[dict]:
    """[{index, title, rel, text}] - paragraphs on separate lines, boxes and story blocks removed."""
    import html as _h
    out = []
    for i, ch in enumerate(load_chapters(book.chapters_dir, book.scene_break, book.interludes_enabled()), 1):
        rel = ""
        if ch.source:
            try:
                rel = ch.source.resolve().relative_to(book.base.resolve()).as_posix()
            except ValueError:
                rel = ch.source.name
        body = _BOX.sub(" ", ch.body)
        body = re.sub(r"<hr\s*/?>", "\n", body)
        body = re.sub(r"</(?:p|div|li|h\d|blockquote)>", "\n", body)
        t = _h.unescape(re.sub(r"<[^>]+>", "", body)).replace("\u00a0", " ")
        t = re.sub(r"[ \t]+", " ", t)
        out.append({"index": i, "title": ch.title, "rel": rel, "text": t})
    return out


# ---------------- helpers ----------------

def _snippet(text: str, a: int, b: int, pad: int = 55) -> tuple[str, str]:
    s, e = max(0, a - pad), min(len(text), b + pad)
    while 0 < s < a and not text[s - 1].isspace():
        s += 1
    while b < e < len(text) and not text[e].isspace():
        e -= 1
    seg = re.sub(r"\s+", " ", text[s:e]).strip()
    hit = re.sub(r"\s+", " ", text[a:b]).strip()
    return ("\u2026" if s > 0 else "") + seg + ("\u2026" if e < len(text) else ""), hit


def _example(text: str, a: int, b: int, pad: int = 55) -> dict:
    snip, hit = _snippet(text, a, min(b, a + 160), pad)
    frag = " ".join(_WORD.findall(text[a:b])[:5])
    nth = 0
    if frag:
        pat = r"\W+".join(re.escape(w) for w in frag.split())
        nth = len(re.findall(pat, text[:a], re.I))
    return {"snippet": snip, "hit": hit, "find": frag, "nth": nth}


def _issue(kind: str, ch: dict, key: str, label: str, examples: list[dict], count: int, detail: str = "", word: str = "") -> dict:
    return {"id": f"{kind}|{ch['rel']}|{key}", "kind": kind, "chapter": ch["index"], "rel": ch["rel"], "key": key,
            "label": label, "count": count, "detail": detail, "word": word, "examples": examples}


def _tokens(text: str) -> list[tuple[str, int, int]]:
    return [(m.group(0), m.start(), m.end()) for m in _WORD.finditer(text)]


def _sentences(text: str) -> list[tuple[int, int]]:
    """(start, end) of each sentence, paragraph by paragraph."""
    spans = []
    pos = 0
    for para in text.split("\n"):
        p = _ABBR.sub(lambda m: m.group(0).replace(".", "\u2024"), para)
        s = 0
        for m in _SENT_END.finditer(p):
            spans.append((pos + s, pos + m.start() + 1 + len(p[m.start() + 1:m.end()].rstrip())))
            s = m.end()
        spans.append((pos + s, pos + len(para)))
        pos += len(para) + 1
    return [(a, b) for a, b in spans if text[a:b].strip()]


# ---------------- the checks ----------------

def _repeats(ch: dict, toks, cfg: dict) -> list[dict]:
    text = ch["text"]
    out = []
    skip = set(cfg["repeat_skip"])
    covered: set[int] = set()
    pw = cfg["repeat_phrase_window"]
    if pw:
        low = [t[0].lower().replace("\u2019", "'") for t in toks]
        last: dict[tuple, list[int]] = {}
        clusters: dict[tuple, list[list[int]]] = {}
        for i in range(len(low) - 2):
            g = tuple(low[i:i + 3])
            if all(w in STOP for w in g) or not any(len(w) >= 4 and w not in STOP for w in g) or any(w in skip for w in g):
                continue
            prev = last.get(g)
            if prev is not None and i - prev[-1] <= pw and i - prev[-1] >= 3:
                if clusters.get(g) and clusters[g][-1][-1] == prev[-1]:
                    clusters[g][-1].append(i)
                else:
                    clusters.setdefault(g, []).append([prev[-1], i])
            last[g] = [i]
        found = sorted(((len(c), c, g) for g, lst in clusters.items() for c in lst), key=lambda x: (-x[0], x[1][0]))
        kept: list[tuple[int, int]] = []
        for _n, c, g in found:
            lo, hi = c[0], c[-1] + 3
            if any(min(hi, k1) - max(lo, k0) > 0.4 * min(hi - lo, k1 - k0) for k0, k1 in kept):
                continue          # mostly the same stretch as a repeat already listed
            kept.append((lo, hi))
            covered.update(range(lo, hi))
            a, b = toks[c[0]][1], toks[c[-1] + 2][2]
            phrase = " ".join(g)
            out.append(_issue("repeat", ch, phrase, f"\u201c{phrase}\u201d is used {len(c)} times within {c[-1] - c[0] + 3} words",
                              [_example(text, a, b)], len(c), word=phrase))
    w = cfg["repeat_window"]
    if w:
        n = cfg["repeat_min_letters"]
        pos: dict[str, list[int]] = {}
        for i, (word, a, _b) in enumerate(toks):
            lw = word.lower().replace("\u2019", "'")
            if len(lw) < n or lw in STOP or lw in skip or word[0].isupper():
                continue
            pos.setdefault(lw, []).append(i)
        for lw, idxs in pos.items():
            run = [idxs[0]]
            for i in idxs[1:] + [None]:
                if i is not None and i - run[-1] <= w:
                    run.append(i)
                    continue
                if len(run) >= 2 and not all(j in covered for j in run):
                    a, b = toks[run[0]][1], toks[run[-1]][2]
                    out.append(_issue("repeat", ch, lw, f"\u201c{lw}\u201d is used {len(run)} times within {run[-1] - run[0] + 1} words",
                                      [_example(text, a, b)], len(run), word=lw))
                run = [i] if i is not None else []
    out.sort(key=lambda x: text.find(x["examples"][0]["hit"][:20]))
    return out


def _ly(ch: dict, toks, words: int, cfg: dict) -> list[dict]:
    lim = cfg["ly_per_1000"]
    if not lim or not words:
        return []
    hits = [(w, a, b) for w, a, b in toks if len(w) >= 5 and w.lower().endswith("ly") and w.lower() not in NOT_ADVERBS and not w[0].isupper()]
    rate = len(hits) * 1000 / words
    if rate <= lim or len(hits) < 3:
        return []
    from collections import Counter
    top = Counter(w.lower() for w, _a, _b in hits).most_common(6)
    ex = [_example(ch["text"], a, b) for _w, a, b in hits[:8]]
    return [_issue("ly", ch, "*", f"{len(hits)} -ly adverbs ({rate:.0f} per 1,000 words; your limit is {lim:g})", ex, len(hits),
                   detail=", ".join(f"{w} \u00d7{n}" for w, n in top))]


def _fillers(ch: dict, words: int, cfg: dict) -> list[dict]:
    if not cfg["filler_per_1000"] and not any("=" in w for w in cfg["filler_words"]) or not words:
        return []
    out = []
    for word, lim in _filler_table(cfg["filler_words"], cfg["filler_per_1000"]):
        if not lim:
            continue
        ms = list(re.finditer(r"\b" + re.escape(word) + r"\b", ch["text"], re.I))
        rate = len(ms) * 1000 / words
        if len(ms) >= 3 and rate > lim:
            out.append(_issue("filler", ch, word, f"\u201c{word}\u201d is used {len(ms)} times ({rate:.1f} per 1,000 words; limit {lim:g})",
                              [_example(ch["text"], m.start(), m.end()) for m in ms[:6]], len(ms), word=word))
    return out


def _longs(ch: dict, sents, cfg: dict) -> list[dict]:
    lim = cfg["long_sentence_words"]
    out = []
    if not lim:
        return out
    for a, b in sents:
        n = len(_WORD.findall(ch["text"][a:b]))
        if n > lim:
            key = " ".join(w.lower() for w in _WORD.findall(ch["text"][a:b])[:6])
            out.append(_issue("long", ch, key, f"A sentence of {n} words (limit {lim:g})", [_example(ch["text"], a, b)], n))
    return out


def _openers(ch: dict, sents, cfg: dict) -> list[dict]:
    run_len = cfg["opener_run"]
    if not run_len:
        return []
    firsts = []
    for a, b in sents:
        m = _WORD.search(ch["text"][a:b])
        firsts.append(m.group(0).lower() if m else "")
    out = []
    i = 0
    while i < len(sents):
        j = i
        while j + 1 < len(sents) and firsts[j + 1] == firsts[i] and firsts[i]:
            j += 1
        if firsts[i] and j - i + 1 >= run_len:
            a, b = sents[i][0], sents[j][1]
            n = j - i + 1
            starts = " / ".join(" ".join(ch["text"][x:y].split()[:5]) for x, y in sents[i:j + 1][:5])
            key = f"{firsts[i]}:{' '.join(_WORD.findall(ch['text'][a:b])[:4]).lower()}"
            out.append(_issue("opener", ch, key, f"{n} sentences in a row start with \u201c{firsts[i]}\u201d",
                              [{**_example(ch["text"], a, min(b, a + 160)), "snippet": starts}], n, word=""))
        i = j + 1
    return out


_TAG = re.compile(r"[\"\u201d]\s*,?\s*(?:(?:he|she|they|i|we|it|[A-Z][\w'-]*(?:\s+[A-Z][\w'-]*)?)\s+)?([A-Za-z]+)\b")


def _tags(ch: dict, cfg: dict) -> list[dict]:
    pct, mn = cfg["fancy_tag_percent"], cfg["fancy_tag_min"]
    if not pct:
        return []
    plain = neutral = 0
    fancy = []
    for m in _TAG.finditer(ch["text"]):
        v = m.group(1).lower()
        if v in PLAIN_TAGS:
            plain += 1
        elif v in NEUTRAL_TAGS:
            neutral += 1
        elif v in FANCY_TAGS:
            fancy.append((v, m.start(1), m.end(1)))
    total = plain + neutral + len(fancy)
    if len(fancy) < mn or not total or len(fancy) * 100 / total <= pct:
        return []
    from collections import Counter
    top = Counter(v for v, _a, _b in fancy).most_common(6)
    return [_issue("tags", ch, "*", f"{len(fancy)} of {total} dialogue tags are not said/asked ({len(fancy) * 100 // total}%; limit {pct:g}%)",
                   [_example(ch["text"], a, b, 70) for _v, a, b in fancy[:6]], len(fancy),
                   detail=", ".join(f"{v} \u00d7{n}" for v, n in top) + f"; said/asked \u00d7{plain}")]


# ---------------- ignore list ----------------

def load_ignore(book: Book) -> dict:
    p = book.base / IGNORE_FILE
    d = yaml.safe_load(p.read_text(encoding="utf-8")) if p.is_file() else {}
    d = d if isinstance(d, dict) else {}
    return {"fine": [x for x in (d.get("fine") or []) if isinstance(x, dict) and x.get("id")],
            "words": {k: [str(w).lower() for w in v] for k, v in (d.get("words") or {}).items() if isinstance(v, list)}}


def _save_ignore(book: Book, d: dict) -> None:
    p = book.base / IGNORE_FILE
    out = {"fine": d["fine"], "words": {k: v for k, v in d["words"].items() if v}}
    if not out["fine"] and not out["words"]:
        if p.is_file():
            p.unlink()
        return
    if p.is_file():
        p.with_name(p.name + ".bak").write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
    p.write_text("# Writing checks: things marked as fine. Edit or delete lines to see them again.\n"
                 + yaml.safe_dump(out, sort_keys=False, allow_unicode=True), encoding="utf-8")


def mark_fine(book: Book, issue_id: str, label: str = "", undo: bool = False) -> None:
    d = load_ignore(book)
    d["fine"] = [x for x in d["fine"] if x["id"] != issue_id]
    if not undo:
        if issue_id.split("|", 1)[0] not in KINDS:
            raise ConfigError("unknown kind of check")
        d["fine"].append({"id": issue_id, "label": label[:120]})
    _save_ignore(book, d)


def ignore_word(book: Book, kind: str, word: str, undo: bool = False) -> None:
    if kind not in ("repeat", "filler"):
        raise ConfigError("Only repeated words and filler words can be ignored everywhere.")
    word = word.strip().lower()
    if not word:
        raise ConfigError("no word given")
    d = load_ignore(book)
    lst = [w for w in d["words"].get(kind, []) if w != word]
    if not undo:
        lst.append(word)
    d["words"][kind] = lst
    _save_ignore(book, d)


# ---------------- the whole book ----------------

def check_book(book: Book, include_fine: bool = False) -> dict:
    cfg = settings_for(book)
    ign = load_ignore(book)
    fine_ids = {x["id"] for x in ign["fine"]}
    chapters, totals, hidden = [], {k: 0 for k in KINDS}, 0
    for ch in chapter_plain(book):
        text = ch["text"]
        toks = _tokens(text)
        words = len(toks)
        sents = _sentences(text)
        issues = (_repeats(ch, toks, cfg) + _ly(ch, toks, words, cfg) + _fillers(ch, words, cfg)
                  + _longs(ch, sents, cfg) + _openers(ch, sents, cfg) + _tags(ch, cfg))
        keep = []
        for it in issues:
            skip_word = it["word"] and it["word"] in ign["words"].get(it["kind"], [])
            if skip_word or it["id"] in fine_ids:
                hidden += 1
                if include_fine:
                    it["fine"] = True
                    keep.append(it)
                continue
            keep.append(it)
        counts = {k: sum(1 for i in keep if i["kind"] == k and not i.get("fine")) for k in KINDS}
        for k, n in counts.items():
            totals[k] += n
        chapters.append({"index": ch["index"], "title": ch["title"], "rel": ch["rel"], "words": words,
                         "issues": keep, "counts": counts, "total": sum(counts.values())})
    return {"settings": cfg, "defaults": DEFAULTS, "kinds": KINDS, "chapters": chapters, "totals": totals,
            "total": sum(totals.values()), "hidden": hidden, "ignore": ign}


def save_book_settings(book: Book, values: dict) -> None:
    """Write threshold overrides into this book's book.yaml (checked first so a typo is refused with a plain message)."""
    from .gui import read_settings, write_settings
    clean = {}
    for k, v in values.items():
        if k not in DEFAULTS:
            raise ConfigError(f"{k} is not a writing-check setting")
        clean[k] = v
    probe = Book.__new__(Book)
    probe.data = {"writing_checks": clean}
    settings_for(probe)           # raises with a plain message on a bad value
    data = read_settings(book.base)
    cur = data.get("writing_checks") if isinstance(data.get("writing_checks"), dict) else {}
    cur.update(clean)
    data["writing_checks"] = cur
    write_settings(book.base, data)
