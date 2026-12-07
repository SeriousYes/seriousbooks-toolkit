"""`seriousbooks review`: draft-check report in Markdown. Each check can be switched on or off.

Local checks (no network): repeated words, repeated phrases, AI-isms.
Grok checks (optional, XAI_API_KEY): timeline continuity, plot holes. Suggestions only; nothing is edited.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from importlib import resources
from pathlib import Path

from .config import Book
from .convert import Chapter, find_files, load_chapter, load_chapters
from . import grok as _grok
from .grok import (CONTINUITY_MAX_TOKENS, CONTINUITY_POOL, CONTINUITY_PROMPT_VERSION,
                   DEFAULT_MODEL, DEFAULT_TIMEOUT, GrokError, NO_KEY_MSG, POOL_SIZE,
                   SYNTHESIS_BATCH, api_timeout, continuity_model, continuity_timeout_message,
                   is_timeout, parse_reply, report_cache_use, report_summarizing, safe_print)
from . import progress as jobprog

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
CACHE_VERSION = "1"
DIGEST_CHARS = 12000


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


def digest_cache_dir(book: Book) -> Path:
    return book.base / "output" / ".grok-cache"


def clear_digest_cache(book: Book) -> None:
    d = digest_cache_dir(book)
    if d.is_dir():
        shutil.rmtree(d)


def _digest_payload(c: Chapter) -> str:
    return " ".join(c.text.split())[:DIGEST_CHARS]


def _cache_key(c: Chapter, model: str) -> str:
    h = hashlib.sha256()
    h.update(CACHE_VERSION.encode())
    h.update(b"\0")
    h.update(model.encode())
    h.update(b"\0")
    h.update(c.title.encode("utf-8", errors="replace"))
    h.update(b"\0")
    h.update(_digest_payload(c).encode("utf-8", errors="replace"))
    return h.hexdigest()


def load_cached_digest(book: Book, c: Chapter, model: str):
    p = digest_cache_dir(book) / f"{_cache_key(c, model)}.json"
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or "digest" not in data:
        return None
    return data["digest"]


def save_cached_digest(book: Book, c: Chapter, model: str, digest: dict) -> None:
    d = digest_cache_dir(book)
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{_cache_key(c, model)}.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"v": CACHE_VERSION, "model": model, "title": c.title,
                               "digest": digest}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def _format_digest(i: int, c: Chapter, digest) -> str:
    return f"Chapter {i} ({c.title}): " + json.dumps(digest, ensure_ascii=False)


def _continuity_cache_key(model: str, head: str, ask: list[str], digests: list[str], ref: str) -> str:
    h = hashlib.sha256()
    h.update(CONTINUITY_PROMPT_VERSION.encode())
    h.update(b"\0")
    h.update(model.encode())
    h.update(b"\0")
    h.update(head.encode("utf-8", errors="replace"))
    h.update(b"\0")
    h.update("\n".join(ask).encode("utf-8", errors="replace"))
    h.update(b"\0")
    h.update("\n".join(digests).encode("utf-8", errors="replace"))
    h.update(b"\0")
    h.update((ref or "").encode("utf-8", errors="replace"))
    return h.hexdigest()


def load_cached_continuity(book: Book, model: str, head: str, ask: list[str],
                           digests: list[str], ref: str):
    p = digest_cache_dir(book) / f"cont-{_continuity_cache_key(model, head, ask, digests, ref)}.json"
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or "result" not in data or not isinstance(data["result"], dict):
        return None
    return data["result"]


def save_cached_continuity(book: Book, model: str, head: str, ask: list[str],
                           digests: list[str], ref: str, result: dict) -> None:
    d = digest_cache_dir(book)
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"cont-{_continuity_cache_key(model, head, ask, digests, ref)}.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"v": CONTINUITY_PROMPT_VERSION, "model": model, "result": result},
                              ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def _invoke(call, messages, model, key, **kwargs):
    try:
        return call(messages, model, key, **kwargs)
    except TypeError:
        return call(messages, model, key)


def _ask(call, key, model, system, user, task: str = "review", timeout: int | None = None,
         stream: bool = False, retries: int | None = None, max_tokens: int | None = None) -> dict:
    kw: dict = {"task": task}
    if timeout is not None:
        kw["timeout"] = timeout
    if stream:
        kw["stream"] = True
    if retries is not None:
        kw["retries"] = retries
    if max_tokens is not None:
        kw["max_tokens"] = max_tokens
    return parse_reply(_invoke(call, [{"role": "system", "content": system},
                                      {"role": "user", "content": user}], model, key, **kw))


def _continuity_prompt(digests: list[str], ref: str, ask: list[str], head: str) -> str:
    return (head + ". List only real problems, not style notes. Return compact JSON with keys:\n"
            + "\n".join(ask)
            + "\nUse [] when nothing is wrong. Cite chapter numbers. "
            "Keep each issue and suggestion to one short sentence.\n\n"
            + "\n".join(digests) + (f"\n\nREFERENCE NOTES:\n{ref}" if ref else ""))


def _continuity_or_timeout(call, key, model, sys1, user, task: str, timeout: int) -> dict:
    try:
        try:
            return _ask(call, key, model, sys1, user, task=task, timeout=timeout, stream=True,
                        retries=0, max_tokens=CONTINUITY_MAX_TOKENS)
        except GrokError as e:
            if is_timeout(e) or not _skippable(e):
                raise
            safe_print("Grok sent back an empty or unreadable answer; asking once more...")
            return _ask(call, key, model, sys1, user, task=task, timeout=timeout, stream=True,
                        retries=0, max_tokens=CONTINUITY_MAX_TOKENS)
    except Exception as e:
        if is_timeout(e):
            waited = getattr(e, "waited", None) or timeout
            raise GrokError(continuity_timeout_message(waited)) from e
        raise


def _skippable(e: Exception) -> bool:
    msg = str(e)
    return isinstance(e, _grok.GrokEmpty) or msg.startswith("could not parse the model reply")


def _short_reason(e) -> str:
    if e is None:
        return "no answer"
    if isinstance(e, _grok.GrokEmpty):
        return str(e).rstrip(".")
    return "the answer was not in the expected format"


def _render_grok_sections(res: dict, checks: set[str], model: str, ref: str) -> str:
    out = []
    for k, title in (("timeline", "Timeline continuity"), ("plot", "Plot holes and inconsistencies")):
        if k not in checks:
            continue
        out += [f"## {title} (Grok, suggestions)", "", f"Drafted by `{model}` from per-chapter digests"
                + (" and your reference/ notes" if ref else "") + ". Verify each item before changing anything.", ""]
        items = [x for x in (res or {}).get(k, []) if isinstance(x, dict)]
        if not items:
            out.append("Nothing flagged.\n")
        for x in items:
            chs_ = ", ".join(f"ch{n}" for n in x.get("chapters", []))
            out.append(f"- **{chs_ or 'general'}:** {x.get('issue', '')}"
                       + (f"\n  - Suggestion: {x['suggestion']}" if x.get("suggestion") else ""))
        out.append("")
    return "\n".join(out)


def grok_review(book: Book, chs: list[Chapter], checks: set[str], call=None,
                model: str | None = None, fresh: bool = False) -> str:
    call = call or _grok.call_api
    key = os.environ.get("XAI_API_KEY", "").strip()
    if not key:
        raise GrokError(NO_KEY_MSG)
    model = model or book.grok_model or os.environ.get("XAI_MODEL") or DEFAULT_MODEL
    syn_model = continuity_model(book, model)
    if fresh:
        clear_digest_cache(book)
        safe_print("Ignoring saved chapter summaries...")
    sys1 = "You are a careful continuity editor. Reply with ONLY a JSON object. Use only what the text says."
    n = len(chs)
    safe_print(f"Asking Grok to read {n} chapter{'s' if n != 1 else ''} (this can take a few minutes)...")
    cached_n = sum(1 for c in chs if load_cached_digest(book, c, model) is not None)
    report_cache_use(cached_n, n)
    jobprog.set_phase("Summarizing chapters", [
        {"id": f"ch-{i}", "label": f"Chapter {i}: {c.title}", "kind": "chapter",
         "state": "done" if load_cached_digest(book, c, model) is not None else "waiting",
         "expected": jobprog.expected("review-digest")}
        for i, c in enumerate(chs, 1)
    ])

    def digest_one(i: int, c: Chapter) -> str:
        cached = load_cached_digest(book, c, model)
        if cached is not None:
            jobprog.set_state(f"ch-{i}", "done")
            safe_print(f"Reading chapter {i} of {n}: {c.title} (saved summary)...")
            return _format_digest(i, c, cached)
        report_summarizing(i, n)
        safe_print(f"Reading chapter {i} of {n}: {c.title}...")
        prompt = (f"Chapter {i}: {c.title}\n\nReturn JSON {{\"events\": [{{\"when\": str, \"what\": str}}], "
                  f"\"facts\": [{{\"subject\": str, \"fact\": str}}], \"open_threads\": [str]}}. "
                  f"'when' is any time cue in the text (day, hour, season, 'two days later'). Keep it under 15 items each.\n\n"
                  + _digest_payload(c))
        last = None
        with jobprog.track(f"ch-{i}", expected=jobprog.expected("review-digest")):
            for attempt in (1, 2):
                try:
                    d = _ask(call, key, model, sys1, prompt, task="review-digest", timeout=DEFAULT_TIMEOUT)
                except GrokError as e:
                    # A key/permission problem or timeout affects every chapter: stop. An empty or
                    # unreadable answer for one chapter: try once more, then skip just that chapter.
                    if is_timeout(e) or not _skippable(e):
                        raise
                    last = e
                    continue
                if isinstance(d, dict):
                    save_cached_digest(book, c, model, d)
                return _format_digest(i, c, d)
            jobprog.set_state(f"ch-{i}", "skipped")
        skipped.append((i, c.title, _short_reason(last)))
        safe_print(f"Grok could not summarize chapter {i} ({c.title}); skipping it and going on.")
        return f"Chapter {i} ({c.title}): (no summary; Grok could not read this chapter)"

    skipped: list[tuple[int, str, str]] = []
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
    syn_timeout = api_timeout(book)
    if syn_model != model:
        safe_print(f"Continuity check uses {syn_model}.")
    head = ("Digests of each chapter follow"
            + (", then the author's reference notes (world bible, dramatis personae, outline)" if ref else ""))
    if n <= SYNTHESIS_BATCH:
        user = _continuity_prompt(digests, ref, ask, head)
        cached = load_cached_continuity(book, syn_model, head, ask, digests, ref)
        jobprog.set_phase("Checking continuity", [
            {"id": "continuity", "label": "Checking continuity", "kind": "batch",
             "state": "done" if cached is not None else "waiting",
             "expected": jobprog.expected("review-continuity")}
        ])
        if cached is not None:
            safe_print("Using a saved continuity result...")
            res = cached
        else:
            safe_print("Checking continuity...")
            with jobprog.track("continuity", expected=jobprog.expected("review-continuity")):
                res = _continuity_or_timeout(call, key, syn_model, sys1, user, "review-continuity", syn_timeout)
            save_cached_continuity(book, syn_model, head, ask, digests, ref, res)
    else:
        ranges = [(start, min(start + SYNTHESIS_BATCH, n)) for start in range(0, n, SYNTHESIS_BATCH)]
        n_batches = len(ranges)
        parts: list[dict | None] = [None] * n_batches
        prompts: list[tuple[str, str, list[str]]] = []
        for start, end in ranges:
            part_head = (f"Digests of chapters {start + 1}-{end} of {n} follow"
                         + (", then the author's reference notes" if ref else ""))
            part_digests = digests[start:end]
            user = _continuity_prompt(part_digests, ref, ask, part_head)
            prompts.append((part_head, user, part_digests))
        cached_n = 0
        todo: list[int] = []
        for i, (part_head, user, part_digests) in enumerate(prompts):
            cached = load_cached_continuity(book, syn_model, part_head, ask, part_digests, ref)
            if cached is not None:
                parts[i] = cached
                cached_n += 1
            else:
                todo.append(i)
        if cached_n:
            safe_print(f"Using saved continuity results for {cached_n} of {n_batches} batches")
        jobprog.set_phase("Checking continuity", [
            {"id": f"batch-{i + 1}",
             "label": f"Chapters {ranges[i][0] + 1}-{ranges[i][1]}",
             "kind": "batch",
             "state": "done" if i not in todo else "waiting",
             "expected": jobprog.expected("review-continuity")}
            for i in range(n_batches)
        ] + [{"id": "merge", "label": "Combining the checks", "kind": "step",
              "state": "waiting", "expected": jobprog.expected("review-merge")}])
        if todo:
            if len(todo) == 1:
                start, end = ranges[todo[0]]
                safe_print(f"Checking continuity (chapters {start + 1}-{end} of {n})...")
            else:
                lo, hi = todo[0] + 1, todo[-1] + 1
                if todo == list(range(todo[0], todo[-1] + 1)):
                    label = f"{lo}-{hi}"
                else:
                    label = ", ".join(str(i + 1) for i in todo)
                safe_print(f"Checking continuity, batches {label} of {n_batches} running")

            def run_batch(i: int) -> tuple[int, dict]:
                start, end = ranges[i]
                part_head, user, part_digests = prompts[i]
                with jobprog.track(f"batch-{i + 1}", expected=jobprog.expected("review-continuity")):
                    part = _continuity_or_timeout(call, key, syn_model, sys1, user,
                                                  "review-continuity", syn_timeout)
                save_cached_continuity(book, syn_model, part_head, ask, part_digests, ref, part)
                return i, part

            workers = max(1, min(CONTINUITY_POOL, len(todo), POOL_SIZE))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futs = {pool.submit(run_batch, i): i for i in todo}
                try:
                    for fut in as_completed(futs):
                        i, part = fut.result()
                        parts[i] = part
                        start, end = ranges[i]
                        safe_print(f"Finished continuity batch {i + 1} of {n_batches} "
                                   f"(chapters {start + 1}-{end}).")
                except Exception:
                    for fut in futs:
                        fut.cancel()
                    raise
        batch_results = [
            f"Chapters {start + 1}-{end}: " + json.dumps(part, ensure_ascii=False)
            for (start, end), part in zip(ranges, parts)
        ]
        safe_print("Combining the continuity checks...")
        merge_head = ("These are continuity findings from batches of chapters. Merge them into one JSON with the same keys. "
                      "Deduplicate the same issue")
        merge_cached = load_cached_continuity(book, syn_model, merge_head, ask, batch_results, ref)
        if merge_cached is not None:
            jobprog.set_state("merge", "done")
            safe_print("Using a saved combined continuity result...")
            res = merge_cached
        else:
            with jobprog.track("merge", expected=jobprog.expected("review-merge")):
                res = _continuity_or_timeout(call, key, syn_model, sys1,
                                             _continuity_prompt(batch_results, ref, ask, merge_head),
                                             "review-merge", syn_timeout)
            save_cached_continuity(book, syn_model, merge_head, ask, batch_results, ref, res)
    out = _render_grok_sections(res, checks, syn_model, ref)
    if skipped:
        lines = ["## Chapters Grok could not read", "",
                 "Grok gave an empty or unreadable answer for these chapters twice, so the continuity check "
                 "went on without them. Running the review again usually works; only these chapters are re-read.", ""]
        lines += [f"- Chapter {i}: {t} ({why})" for i, t, why in sorted(skipped)]
        out += "\n" + "\n".join(lines) + "\n"
    return out


def run_review(book: Book, checks: set[str], call=None, model: str | None = None,
               fresh: bool = False) -> tuple[str, list[str]]:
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
            out.append(grok_review(book, chs, g, call or _grok.call_api, model, fresh=fresh))
        except GrokError as e:
            notes.append(str(e))
            out.append("## Grok checks skipped\n\n" + str(e) + "\n")
    return "\n".join(out), notes
