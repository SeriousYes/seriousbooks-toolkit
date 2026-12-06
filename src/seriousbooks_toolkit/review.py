"""`seriousbooks review`: draft-check report in Markdown. Each check can be switched on or off.

Local checks (no network): repeated words, repeated phrases, AI-isms.
Grok checks (optional, XAI_API_KEY): timeline continuity, plot holes. Suggestions only; nothing is edited.
"""
from __future__ import annotations

import json
import os
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from importlib import resources
from pathlib import Path

from .config import Book
from .convert import Chapter, find_files, load_chapter, load_chapters
from . import grok as _grok
from .grok import (DEFAULT_MODEL, GrokError, NO_KEY_MSG, POOL_SIZE,
                   parse_reply, safe_print)

LOCAL = ("repeats", "phrases", "aiisms")
GROK = ("timeline", "plot")
ALL = LOCAL + GROK

STOP = set("""a about above after again all also am an and any are aren't as at be because been before being below between
both but by can can't cannot could couldn't did didn't do does doesn't doing don't down during each few for from further had
hadn't has hasn't have haven't having he he'd he'll he's her here hers herself him himself his how i i'd i'll i'm i've if in
into is isn't it it's its itself just let's me more most mustn't my myself no nor not now of off on once only or other ought
our ours ourselves out over own same shan't she she'd she'll she's should shouldn't so some such than that that's the their
theirs them themselves then there there's these they they'd they'll they're they've this those through to too under until up
very was wasn't we we'd we'll we're we've were weren't what what's when where which while who who's whom why will with won't
would wouldn't you you'd you'll you're you've your yours yourself yourselves said one like back get got go going went
""".split())
WORD = re.compile(r"[a-z]+(?:'[a-z]+)?")


def words_of(text: str) -> list[str]:
    return WORD.findall(text.lower().replace("\u2019", "'"))


def _where(per_ch: dict[int, int], limit: int = 8) -> str:
    items = sorted(per_ch.items())
    s = ", ".join(f"ch{c} x{n}" for c, n in items[:limit])
    return s + (f", +{len(items) - limit} more" if len(items) > limit else "")


def repeated_words(chs: list[Chapter], top: int = 25, per_chapter_top: int = 5, min_len: int = 4) -> str:
    total: Counter = Counter()
    where: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    per: list[Counter] = []
    for i, c in enumerate(chs, 1):
        cnt = Counter(w for w in words_of(c.text) if w not in STOP and len(w) >= min_len)
        per.append(cnt)
        total.update(cnt)
        for w, n in cnt.items():
            where[w][i] = n
    out = ["## Most repeated words", "", f"Stopwords and words under {min_len} letters excluded.", "",
           "| Word | Count | Where |", "|---|---|---|"]
    out += [f"| {w} | {n} | {_where(where[w])} |" for w, n in total.most_common(top)]
    out += ["", "### Per chapter", ""]
    for i, (c, cnt) in enumerate(zip(chs, per), 1):
        out.append(f"- **ch{i} {c.title}:** " + (", ".join(f"{w} ({n})" for w, n in cnt.most_common(per_chapter_top)) or "none"))
    return "\n".join(out) + "\n"


def repeated_phrases(chs: list[Chapter], min_count: int = 3, top: int = 25) -> str:
    total: Counter = Counter()
    where: dict[tuple, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    for i, c in enumerate(chs, 1):
        toks = words_of(c.text)
        for n in range(2, 6):
            for j in range(len(toks) - n + 1):
                g = tuple(toks[j:j + n])
                if g[0] in STOP or g[-1] in STOP or all(t in STOP for t in g):
                    continue
                total[g] += 1
                where[g][i] += 1
    hits = [(g, n) for g, n in total.items() if n >= min_count]
    # prefer longer phrases; drop a phrase contained in a longer one with the same count
    keep = [(g, n) for g, n in hits if not any(len(h) > len(g) and m == n and " ".join(g) in " ".join(h) for h, m in hits)]
    keep.sort(key=lambda x: (-x[1], -len(x[0])))
    out = ["## Repeated phrases (2-5 words)", "", f"Phrases used at least {min_count} times, not starting or ending on a stopword.", ""]
    if not keep:
        return "\n".join(out + ["None found."]) + "\n"
    out += ["| Phrase | Count | Where |", "|---|---|---|"]
    out += [f"| {' '.join(g)} | {n} | {_where(where[g])} |" for g, n in keep[:top]]
    return "\n".join(out) + "\n"


def load_ai_phrases(book: Book) -> list[str]:
    lines = resources.files("seriousbooks_toolkit").joinpath("aiisms.txt").read_text(encoding="utf-8").splitlines()
    cfg = (book.data.get("review") or {})
    extra = cfg.get("ai_phrases_file")
    if extra:
        lines += (book.base / extra).read_text(encoding="utf-8").splitlines()
    return sorted({l.strip().lower().replace("\u2019", "'") for l in lines if l.strip() and not l.startswith("#")})


def ai_isms(chs: list[Chapter], phrases: list[str]) -> str:
    out = ["## AI-ism detector", "", f"{len(phrases)} phrases checked (edit `aiisms.txt` or set `review.ai_phrases_file`).", ""]
    total = 0
    for i, c in enumerate(chs, 1):
        text = " ".join(c.text.lower().replace("\u2019", "'").split())
        hits = []
        for p in phrases:
            for m in re.finditer(rf"(?<![a-z']){re.escape(p)}(?![a-z])", text):
                a = max(0, m.start() - 40)
                hits.append((p, text[a:m.end() + 40]))
        if hits:
            total += len(hits)
            counts = Counter(p for p, _ in hits)
            out.append(f"- **ch{i} {c.title}:** {len(hits)} hit(s): " + ", ".join(f"{p} x{n}" for p, n in counts.most_common()))
            seen = set()
            for p, ctx in hits:
                if p not in seen:
                    seen.add(p)
                    out.append(f"  - ...{ctx}...")
    out.append("" if total else "No hits.")
    out.append(f"\nTotal: {total} hit(s).")
    return "\n".join(out) + "\n"


# ---- Grok-assisted ---------------------------------------------------------
def reference_text(book: Book, limit: int = 20000) -> str:
    d = book.reference_dir
    if not d.is_dir():
        return ""
    parts = []
    for p in sorted(d.rglob("*")):
        if p.is_file() and p.suffix.lower() in (".md", ".txt", ".docx", ".markdown"):
            c = load_chapter(p)
            parts.append(f"### {p.relative_to(d)}\n{' '.join(c.text.split())}")
    return "\n\n".join(parts)[:limit]


def _ask(call, key, model, system, user, task: str = "review") -> dict:
    return parse_reply(call([{"role": "system", "content": system}, {"role": "user", "content": user}],
                            model, key, task=task))


def grok_review(book: Book, chs: list[Chapter], checks: set[str], call=None, model: str | None = None) -> str:
    call = call or _grok.call_api
    key = os.environ.get("XAI_API_KEY", "").strip()
    if not key:
        raise GrokError(NO_KEY_MSG)
    model = model or book.grok_model or os.environ.get("XAI_MODEL") or DEFAULT_MODEL
    sys1 = "You are a careful continuity editor. Reply with ONLY a JSON object. Use only what the text says."
    n = len(chs)
    safe_print(f"Asking Grok to read {n} chapter{'s' if n != 1 else ''} (this can take a few minutes)...")

    def digest_one(i: int, c: Chapter) -> str:
        safe_print(f"Reading chapter {i} of {n}: {c.title}...")
        d = _ask(call, key, model, sys1,
                 f"Chapter {i}: {c.title}\n\nReturn JSON {{\"events\": [{{\"when\": str, \"what\": str}}], "
                 f"\"facts\": [{{\"subject\": str, \"fact\": str}}], \"open_threads\": [str]}}. "
                 f"'when' is any time cue in the text (day, hour, season, 'two days later'). Keep it under 15 items each.\n\n"
                 + " ".join(c.text.split())[:12000],
                 task="review-digest")
        return f"Chapter {i} ({c.title}): " + json.dumps(d, ensure_ascii=False)

    digests = [""] * n
    workers = max(1, min(POOL_SIZE, n))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(digest_one, i, c): i for i, c in enumerate(chs, 1)}
        try:
            for fut in as_completed(futs):
                i = futs[fut]
                digests[i - 1] = fut.result()
        except Exception:
            for fut in futs:
                fut.cancel()
            raise
    ref = reference_text(book)
    ask = []
    if "timeline" in checks:
        ask.append('"timeline": [{"chapters": [int], "issue": str, "suggestion": str}]  (impossible or inconsistent timing, '
                   "day/night or season slips, ages, durations)")
    if "plot" in checks:
        ask.append('"plot": [{"chapters": [int], "issue": str, "suggestion": str}]  (plot holes, contradictions of fact, '
                   "dropped threads, mismatches with the reference notes)")
    safe_print("Checking continuity...")
    res = _ask(call, key, model, sys1,
               "Digests of each chapter follow" + (", then the author's reference notes (world bible, dramatis personae, outline)" if ref else "")
               + ". Find problems. Return JSON with keys:\n" + "\n".join(ask) + "\nUse [] when nothing is wrong. Cite chapter numbers.\n\n"
               + "\n".join(digests) + (f"\n\nREFERENCE NOTES:\n{ref}" if ref else ""),
               task="review-continuity")
    out = []
    for k, title in (("timeline", "Timeline continuity"), ("plot", "Plot holes and inconsistencies")):
        if k not in checks:
            continue
        out += [f"## {title} (Grok, suggestions)", "", f"Drafted by `{model}` from per-chapter digests"
                + (" and your reference/ notes" if ref else "") + ". Verify each item before changing anything.", ""]
        items = [x for x in res.get(k, []) if isinstance(x, dict)]
        if not items:
            out.append("Nothing flagged.\n")
        for x in items:
            chs_ = ", ".join(f"ch{n}" for n in x.get("chapters", []))
            out.append(f"- **{chs_ or 'general'}:** {x.get('issue', '')}" + (f"\n  - Suggestion: {x['suggestion']}" if x.get("suggestion") else ""))
        out.append("")
    return "\n".join(out)


def run_review(book: Book, checks: set[str], call=None, model: str | None = None) -> tuple[str, list[str]]:
    """Returns (markdown report, notes about skipped checks)."""
    notes: list[str] = []
    chs = load_chapters(book.chapters_dir, book.scene_break, book.interludes_enabled(), notes)
    from .wordcount import chapter_words
    words = sum(chapter_words(c) for c in chs)
    out = [f"# Draft review: {book.title}", "", f"{len(chs)} chapters, about {words:,} words. Checks run: {', '.join(sorted(checks))}.", ""]
    if "repeats" in checks:
        out.append(repeated_words(chs))
    if "phrases" in checks:
        out.append(repeated_phrases(chs))
    if "aiisms" in checks:
        out.append(ai_isms(chs, load_ai_phrases(book)))
    g = checks & set(GROK)
    if g:
        try:
            out.append(grok_review(book, chs, g, call or _grok.call_api, model))
        except GrokError as e:
            notes.append(str(e))
            out.append("## Grok checks skipped\n\n" + str(e) + "\n")
    return "\n".join(out), notes
