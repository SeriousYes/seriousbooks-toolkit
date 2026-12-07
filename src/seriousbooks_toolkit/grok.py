"""Optional: draft a description, 7 KDP keywords and a character list with the xAI API.

OpenAI-compatible endpoint (https://api.x.ai/v1). Key comes from XAI_API_KEY only.
Nothing here edits your book or config: it writes a review file for you to read.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request

from .config import Book
from .convert import load_chapters

BASE_URL = "https://api.x.ai/v1"
DEFAULT_MODEL = "grok-4.7"
MAX_CHARS = 60_000  # manuscript text sent to the API; long books are sampled evenly
DEFAULT_TIMEOUT = 120  # seconds per digest (and other short) API call
DEFAULT_SYNTHESIS_TIMEOUT = 600  # seconds for the long continuity / merge call
RETRIES = 1  # one retry after a timeout or a 429/5xx (short calls only)
POOL_SIZE = 4  # concurrent chapter digest calls
PROGRESS_EVERY = 30  # seconds between progress lines on streamed calls
monotonic = time.monotonic  # patchable in tests
SYNTHESIS_BATCH = 12  # chapters per continuity batch before a merge
CONTINUITY_POOL = 3  # concurrent continuity batch calls (the merge still runs after)
CONTINUITY_MAX_TOKENS = 4096  # cap continuity/merge replies; findings stay short
CONTINUITY_PROMPT_VERSION = "2"  # bump when the continuity prompt or schema changes

# Text models listed at https://docs.x.ai/docs/models (not image, video, or voice).
GROK_TEXT_MODELS = (
    "grok-4.7",
    "grok-4.6",
    "grok-4.5",
    "grok-4.3",
    "grok-4.20-0309-reasoning",
    "grok-4.20-0309-non-reasoning",
)

NO_KEY_MSG = ("XAI_API_KEY is not set, so the Grok feature is skipped.\n"
              "Get a key at https://console.x.ai, then set the XAI_API_KEY environment variable.\n"
              "If you just set the key, close the toolkit completely and open it again "
              "(from the Start menu or Applications) so it can see the new key.\n"
              "(The EPUB build itself never needs a key.)")

CONTINUITY_TIMEOUT_MSG = (
    "Grok took longer than {n} seconds on the continuity check; "
    "your chapter summaries were saved, so running it again will be faster."
)


class GrokError(Exception):
    pass


class GrokEmpty(GrokError):
    """The API answered (HTTP 200) but the reply had no text."""


class GrokTimeout(GrokError):
    """The API did not finish within the call's timeout. Not a connection failure."""

    def __init__(self, message: str, waited: int = DEFAULT_TIMEOUT):
        super().__init__(message)
        self.waited = waited


_PRINT_LOCK = threading.Lock()


def safe_print(*args, **kwargs) -> None:
    """Print that never crashes when stdout/stderr is None (pythonw) and always flushes."""
    stream = kwargs.pop("file", None)
    if stream is None:
        stream = sys.stdout
    if stream is None:
        stream = sys.stderr
    if stream is None:
        return
    sep = kwargs.pop("sep", " ")
    end = kwargs.pop("end", "\n")
    line = (" " if sep is None else sep).join(str(a) for a in args) + ("\n" if end is None else end)
    try:
        # One write per line, under a lock, so lines from parallel chapter reads never run together.
        with _PRINT_LOCK:
            stream.write(line)
            stream.flush()
    except (OSError, ValueError, AttributeError):
        return



def format_elapsed(seconds: float) -> str:
    """Human elapsed time: 45s, 1m, 1m30s."""
    s = max(0, int(seconds))
    m, sec = divmod(s, 60)
    if m == 0:
        return f"{s}s"
    return f"{m}m{sec}s" if sec else f"{m}m"


def format_progress_wait(elapsed: float, chars: int = 0) -> str:
    """Heartbeat line while a Grok call is in flight."""
    text = f"Still waiting on Grok... {format_elapsed(elapsed)}"
    if chars:
        text += f", {chars:,} characters so far"
    return text


def report_cache_use(cached: int, total: int) -> None:
    if cached <= 0 or total <= 0:
        return
    unit = "chapter" if total == 1 else "chapters"
    safe_print(f"Using saved summaries for {cached} of {total} {unit}")


def report_summarizing(index: int, total: int) -> None:
    safe_print(f"Summarizing chapter {index} of {total}")


def report_step(label: str, step: int, total: int) -> None:
    safe_print(f"{label}, step {step} of {total}")


def report_written(paths) -> None:
    rows = [str(p) for p in (paths if isinstance(paths, (list, tuple)) else [paths]) if p]
    if not rows:
        return
    if len(rows) == 1:
        safe_print(f"Wrote {rows[0]}")
    else:
        safe_print("Wrote:")
        for row in rows:
            safe_print(f"  {row}")


def invoke_call(call, messages, model, key, **kwargs):
    """Call an API hook, ignoring extra kwargs if the hook is a simple test double."""
    try:
        return call(messages, model, key, **kwargs)
    except TypeError:
        return call(messages, model, key)


def draft_timeout_message(task: str, waited: int, saved_summaries: bool = False) -> str:
    label = {
        "listing": "the store listing copy",
        "blurb": "the blurb and back cover",
        "synopsis": "the chapter summaries and synopsis",
        "bible": "the series bible",
    }.get(task, "this draft")
    msg = f"Grok took longer than {int(waited)} seconds on {label}."
    if saved_summaries:
        msg += " Your chapter summaries were saved, so running it again will be faster."
    else:
        msg += " Try again in a moment."
    return msg


def is_timeout(exc: BaseException) -> bool:
    """True when the failure is a read/connect timeout, not a dropped connection."""
    seen: set[int] = set()
    cur: BaseException | None = exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        if isinstance(cur, (TimeoutError, GrokTimeout)):
            return True
        reason = getattr(cur, "reason", None)
        if isinstance(reason, TimeoutError):
            return True
        text = str(reason if reason not in (None, "") else cur).lower()
        if "timed out" in text or "timeout" in text or "time out" in text:
            return True
        cur = getattr(cur, "__cause__", None) or getattr(cur, "__context__", None)
    return False


def _as_timeout(raw, default: int) -> int:
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return default
    return n if n > 0 else default


def api_timeout(book: Book | None = None, default: int = DEFAULT_SYNTHESIS_TIMEOUT) -> int:
    """Seconds for a long continuity/merge call. Env XAI_TIMEOUT, then book.yaml
    `grok_timeout` or `grok.timeout`, then 600."""
    env = (os.environ.get("XAI_TIMEOUT") or "").strip()
    if env:
        parsed = _as_timeout(env, 0)
        if parsed:
            return parsed
    if book is not None:
        data = book.data or {}
        raw = data.get("grok_timeout")
        if raw is None:
            grok_cfg = data.get("grok")
            if isinstance(grok_cfg, dict):
                raw = grok_cfg.get("timeout")
        if raw is not None and raw != "":
            return _as_timeout(raw, default)
    return default


def continuity_model(book: Book | None, default: str) -> str:
    """Optional `grok.continuity_model` in book.yaml; otherwise `default` (usually grok-4.7)."""
    if book is None:
        return default
    grok_cfg = (book.data or {}).get("grok")
    if isinstance(grok_cfg, dict):
        raw = str(grok_cfg.get("continuity_model") or "").strip()
        if raw:
            return raw
    return default


def continuity_timeout_message(waited: int) -> str:
    return CONTINUITY_TIMEOUT_MSG.format(n=int(waited))


def explain_error(exc: BaseException, timeout: int | None = None) -> str:
    """A short, plain-English error for the GUI and CLI. Never includes keys or manuscript text.

    Timeouts do not blame the internet. Connection errors do.
    """
    if isinstance(exc, GrokError):
        return str(exc)
    if isinstance(exc, urllib.error.HTTPError):
        code = exc.code
        if code in (401, 403):
            return ("The xAI API rejected the key (HTTP %s). Check XAI_API_KEY, then close the "
                    "toolkit and open it again so it can see the new key." % code)
        if code == 429:
            return "The xAI API said too many requests (HTTP 429). Wait a moment and try again."
        return f"The xAI API returned an error (HTTP {code}). Try again in a moment."
    waited = DEFAULT_TIMEOUT if timeout is None else int(timeout)
    if is_timeout(exc):
        return (f"The xAI API didn't respond in time (waited {waited} seconds). "
                "Try again in a moment.")
    text = str(getattr(exc, "reason", "") or exc)
    if isinstance(exc, (urllib.error.URLError, ConnectionError)) or "urlopen" in str(exc).lower():
        return f"Could not reach the xAI API ({text}). Check your internet connection and try again."
    return f"Something went wrong: {exc}"


def _env_proxies() -> dict[str, str]:
    """Proxies from the environment only. Windows auto-proxy detection can hang for minutes
    with no network connection, which looks like a stuck GUI."""
    proxies: dict[str, str] = {}
    for scheme in ("http", "https"):
        val = (os.environ.get(f"{scheme}_proxy") or os.environ.get(f"{scheme.upper()}_PROXY") or "").strip()
        if val:
            proxies[scheme] = val
    return proxies


def open_url(req: urllib.request.Request, timeout: int = DEFAULT_TIMEOUT, retries: int = RETRIES):
    """urlopen with a per-call timeout, one retry, and no Windows auto-proxy lookup.

    Raises urllib.error.HTTPError / URLError. Does not log the request body or headers.
    """
    opener = urllib.request.build_opener(urllib.request.ProxyHandler(_env_proxies()))
    attempts = max(1, int(retries) + 1)
    last: BaseException | None = None
    for i in range(attempts):
        try:
            return opener.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            # Retry rate limits and server errors; leave other 4xx alone.
            if e.code in (429, 500, 502, 503, 504) and i < attempts - 1:
                try:
                    e.read()
                except Exception:
                    pass
                last = e
                time.sleep(1)
                continue
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = e
            if i < attempts - 1:
                time.sleep(1)
                continue
            raise
    raise last or TimeoutError("request failed")


def _urlopen(req, timeout: int = DEFAULT_TIMEOUT, retries: int = RETRIES):
    """Hook that tests can patch. Defaults to open_url."""
    return open_url(req, timeout=timeout, retries=retries)


def _decode_line(line) -> str:
    if isinstance(line, (bytes, bytearray)):
        return line.decode("utf-8", errors="replace")
    return str(line)


def _read_sse(resp, on_chars=None) -> str:
    """Collect `delta.content` from an OpenAI-compatible SSE stream. Ignores reasoning tokens."""
    chunks: list[str] = []
    total = 0
    readline = getattr(resp, "readline", None)
    if not callable(readline):
        raw = resp.read()
        text = _decode_line(raw)
        out = _parse_sse_body(text)
        if on_chars:
            on_chars(len(out))
        return out
    while True:
        line = readline()
        if not line:
            break
        piece = _sse_content(_decode_line(line))
        if piece is _SSE_DONE:
            break
        if piece:
            chunks.append(piece)
            total += len(piece)
            if on_chars:
                on_chars(total)
    text = "".join(chunks)
    if not text:
        raise GrokEmpty("Grok sent back an empty answer.")
    return text


_SSE_DONE = object()


def _sse_content(line: str):
    line = line.strip()
    if not line or line.startswith(":"):
        return ""
    if not line.startswith("data:"):
        return ""
    data = line[5:].strip()
    if data == "[DONE]":
        return _SSE_DONE
    try:
        obj = json.loads(data)
    except ValueError:
        return ""
    choices = obj.get("choices") or []
    if not choices:
        return ""
    ch0 = choices[0] or {}
    delta = ch0.get("delta") or {}
    piece = delta.get("content")
    if piece:
        return str(piece)
    msg = ch0.get("message") or {}
    if msg.get("content"):
        return str(msg["content"])
    return ""


def _parse_sse_body(text: str) -> str:
    chunks: list[str] = []
    for line in text.splitlines():
        piece = _sse_content(line)
        if piece is _SSE_DONE:
            break
        if piece:
            chunks.append(piece)
    out = "".join(chunks)
    if not out:
        raise GrokEmpty("Grok sent back an empty answer.")
    return out


def manuscript_excerpt(book: Book, max_chars: int = MAX_CHARS) -> str:
    chapters = load_chapters(book.chapters_dir, book.scene_break)
    parts = [f"## {c.title}\n{' '.join(c.text.split())}" for c in chapters]
    if sum(map(len, parts)) <= max_chars:
        return "\n\n".join(parts)
    per = max_chars // len(parts)
    return "\n\n".join(p[:per] for p in parts)


def build_messages(book: Book, excerpt: str) -> list[dict]:
    system = ("You are an editor helping an indie author prepare a Kindle Direct Publishing listing. "
              "Reply with ONLY a JSON object, no markdown fences. Use only facts found in the manuscript.")
    user = (f"Book: {book.title} by {book.author}.\n\n"
            "Return JSON with exactly these keys:\n"
            '  "description": back-cover style book description, 120-200 words, no spoilers for the ending;\n'
            '  "keywords": exactly 7 KDP keyword phrases (each under 50 characters);\n'
            '  "tagline": one punchy line under 12 words;\n'
            '  "short_blurb": 40-60 word back-cover blurb;\n'
            '  "characters": list of {"name": str, "description": str} (one sentence each, '
            "major characters only).\n\nMANUSCRIPT:\n" + excerpt)
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def call_api(messages: list[dict], model: str, api_key: str, base_url: str = BASE_URL,
             timeout: int = DEFAULT_TIMEOUT, retries: int = RETRIES, task: str = "chat",
             stream: bool = False, progress_every: int | None = None,
             max_tokens: int | None = None) -> str:
    payload = {"model": model, "messages": messages, "temperature": 0.4}
    if stream:
        payload["stream"] = True
    if max_tokens:
        payload["max_tokens"] = int(max_tokens)
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"})
    status = None
    meta: dict = {}
    t0 = monotonic()
    if progress_every is None:
        progress_every = PROGRESS_EVERY if stream else 0
    stop = threading.Event()
    chars = {"n": 0}
    if progress_every and progress_every > 0:
        def heartbeat() -> None:
            while not stop.wait(progress_every):
                safe_print(format_progress_wait(monotonic() - t0, chars["n"]))
        threading.Thread(target=heartbeat, daemon=True, name="grok-progress").start()
    try:
        try:
            with _urlopen(req, timeout=timeout, retries=retries) as r:
                status = getattr(r, "status", None) or getattr(r, "code", None) or 200
                if stream:
                    def _on_chars(n):
                        chars.update(n=n)
                        from . import progress as jobprog
                        jobprog.note_chars(n)
                    out = _read_sse(r, on_chars=_on_chars)
                    meta["chars"] = len(out)
                    return out
                body = json.load(r)
                ch0 = (body.get("choices") or [{}])[0] or {}
                meta["finish"] = ch0.get("finish_reason")
                content = (ch0.get("message") or {}).get("content") or ""
                meta["chars"] = len(content)
                if not content.strip():
                    why = meta["finish"] or "unknown"
                    raise GrokEmpty("Grok sent back an empty answer (finish reason: %s)." % why)
                return content
        except urllib.error.HTTPError as e:
            status = e.code
            detail = e.read().decode(errors="replace")[:300]
            if e.code in (401, 403):
                raise GrokError(explain_error(e, timeout=timeout)) from e
            raise GrokError(f"{explain_error(e, timeout=timeout)} {detail}".strip()) from e
        except (urllib.error.URLError, TimeoutError, OSError, KeyError, ValueError) as e:
            if is_timeout(e):
                raise GrokTimeout(explain_error(e, timeout=timeout), waited=int(timeout)) from e
            raise GrokError(explain_error(e, timeout=timeout)) from e
    finally:
        stop.set()
        try:
            from . import diaglog
            diaglog.grok_call(model=model, task=task, duration=monotonic() - t0, http_status=status,
                              finish=meta.get("finish"), chars=meta.get("chars"))
        except Exception:
            pass



def parse_reply(text: str) -> dict:
    text = text or ""
    m = re.search(r"\{.*\}", text, re.S)
    try:
        data = json.loads(m.group(0)) if m else {}
    except ValueError:
        data = {}
    if not data:
        raise GrokError("could not parse the model reply as JSON; raw reply:\n" + text[:500])
    return data


def render(book: Book, data: dict, model: str) -> str:
    kws = [str(k) for k in data.get("keywords", [])][:7]
    out = [f"# Grok suggestions for {book.title}", "",
           f"Drafted by `{model}`. Review and edit before using anything. Nothing here has been applied to your book.", "",
           "## Book description", "", str(data.get("description", "")).strip(), "",
           "## KDP keywords (7)", ""]
    out += [f"{i}. {k}" for i, k in enumerate(kws, 1)]
    if len(kws) != 7:
        out.append(f"\n(Note: the model returned {len(kws)} keywords, not 7.)")
    out += ["", "## Tagline", "", str(data.get("tagline", "")).strip(), "",
            "## Short blurb (back cover)", "", str(data.get("short_blurb", "")).strip()]
    out += ["", "## Characters", "", "Paste into `dramatis_personae:` in your config if you like it:", "", "```yaml",
            "dramatis_personae:"]
    for c in data.get("characters", []):
        if isinstance(c, dict) and c.get("name"):
            out += [f"  - name: {json.dumps(str(c['name']))}",
                    f"    description: {json.dumps(str(c.get('description', '')))}"]
    out += ["```", ""]
    return "\n".join(out)


def run(book: Book, out_path: str, model: str | None = None, call=None) -> str:
    """Returns the output path. Raises GrokError (including when no key is set)."""
    return _run_draft(book, "listing", out_path, model, call)



# ---- more helpers: blurb / back cover, chapter summaries + synopsis, series bible ------------------
TASKS = {
    "listing": "description, 7 KDP keywords, tagline, short blurb and characters",
    "blurb": "back-cover copy, a short blurb, a tagline and hook lines",
    "synopsis": "a one-line summary per chapter plus short and full synopses",
    "bible": "a series bible draft: characters, places, terms, timeline and open threads",
}

_SYSTEM = ("You are an editor helping an indie author. Reply with ONLY a JSON object, no markdown fences. "
           "Use only facts found in the manuscript; never invent plot events.")


def task_messages(book: Book, task: str, excerpt: str, titles: list[str]) -> list[dict]:
    head = f"Book: {book.title} by {book.author}."
    if book.data.get("series"):
        head += f" Series: {book.data['series']}" + (f" #{book.data['number']}" if book.data.get("number") else "") + "."
    if task == "blurb":
        ask = ('Return JSON with keys: "back_cover": 150-200 word back-cover copy in present tense, no spoilers for the ending; '
               '"short_blurb": 40-60 words; "tagline": under 12 words; "hooks": list of 3 one-line hooks for ads or posts.')
    elif task == "synopsis":
        ask = ('Return JSON with keys: "chapters": list of {"title": str, "summary": str} with exactly one entry per chapter, '
               "in this order: " + json.dumps(titles) + ', each summary 1-2 sentences; '
               '"synopsis_short": about 150 words; "synopsis_full": 500-800 words for an agent or editor, '
               "including the ending.")
    elif task == "bible":
        ask = ('Return JSON with keys: "characters": list of {"name", "role", "description", "relationships"}; '
               '"places": list of {"name", "description"}; "terms": list of {"term", "definition"} (invented words, '
               'titles, magic, technology); "timeline": list of short strings in story order; '
               '"open_threads": list of unresolved questions or setups for a sequel.')
    else:
        raise GrokError(f"unknown Grok task {task!r}. Valid: {', '.join(TASKS)}")
    return [{"role": "system", "content": _SYSTEM},
            {"role": "user", "content": f"{head}\n\n{ask}\n\nMANUSCRIPT:\n{excerpt}"}]


def _yaml_list(key: str, rows: list[dict], fields: tuple[str, str]) -> list[str]:
    out = ["```yaml", f"{key}:"]
    for r in rows:
        if isinstance(r, dict) and r.get(fields[0]):
            out += [f"  - {fields[0]}: {json.dumps(str(r[fields[0]]))}",
                    f"    {fields[1]}: {json.dumps(str(r.get(fields[1], '')))}"]
    return out + ["```"]


def render_task(book: Book, task: str, data: dict, model: str) -> str:
    s = lambda k: str(data.get(k, "")).strip()  # noqa: E731
    out = [f"# Grok {task} draft for {book.title}", "",
           f"Drafted by `{model}`. Review and edit before using anything. Nothing here has been applied to your book.", ""]
    if task == "blurb":
        out += ["## Back cover", "", s("back_cover"), "", "## Short blurb", "", s("short_blurb"), "",
                "## Tagline", "", s("tagline"), "", "## Hooks", ""]
        out += [f"- {h}" for h in data.get("hooks", []) if str(h).strip()]
    elif task == "synopsis":
        out += ["## Chapter summaries", ""]
        for i, c in enumerate(data.get("chapters", []), 1):
            if isinstance(c, dict):
                out.append(f"{i}. **{c.get('title', '')}**: {c.get('summary', '')}")
        out += ["", "## Short synopsis", "", s("synopsis_short"), "",
                "## Full synopsis (includes the ending)", "", s("synopsis_full")]
    elif task == "bible":
        out += ["## Characters", ""]
        for c in data.get("characters", []):
            if isinstance(c, dict) and c.get("name"):
                line = f"- **{c['name']}**" + (f" ({c['role']})" if c.get("role") else "") + f": {c.get('description', '')}"
                out.append(line + (f" Relationships: {c['relationships']}" if c.get("relationships") else ""))
        out += ["", "## Places", ""] + [f"- **{p.get('name')}**: {p.get('description', '')}"
                                         for p in data.get("places", []) if isinstance(p, dict) and p.get("name")]
        out += ["", "## Terms", ""] + [f"- **{t.get('term')}**: {t.get('definition', '')}"
                                        for t in data.get("terms", []) if isinstance(t, dict) and t.get("term")]
        out += ["", "## Timeline", ""] + [f"{i}. {t}" for i, t in enumerate(data.get("timeline", []), 1)]
        out += ["", "## Open threads", ""] + [f"- {t}" for t in data.get("open_threads", [])]
        out += ["", "## Paste into book.yaml if you like it", ""]
        out += _yaml_list("dramatis_personae", data.get("characters", []), ("name", "description"))
        out += [""] + _yaml_list("glossary", data.get("terms", []), ("term", "definition"))
        out += ["", "Tip: save the parts you keep as `reference/world-bible.md`; it goes into the author edition only."]
    return "\n".join(out) + "\n"



DRAFT_STEP = {
    "listing": "Writing the store listing copy",
    "blurb": "Writing the blurb and back cover",
    "synopsis": "Writing the chapter summaries and synopsis",
    "bible": "Writing the series bible",
}


def _emptyish(exc: BaseException) -> bool:
    if isinstance(exc, GrokEmpty):
        return True
    msg = str(exc)
    return msg.startswith("could not parse the model reply") or "empty answer" in msg.lower()


def _ask_draft(call, messages, model, key, *, task: str, timeout: int,
               saved_summaries: bool = False) -> dict:
    """Streamed draft call with the long idle timeout; retry once on timeout or an empty reply."""
    last: BaseException | None = None
    for attempt in (1, 2):
        try:
            raw = invoke_call(call, messages, model, key, task=task, timeout=timeout,
                              stream=True, retries=0)
            return parse_reply(raw)
        except Exception as e:
            last = e
            retryable = is_timeout(e) or _emptyish(e)
            if attempt == 1 and retryable:
                if is_timeout(e):
                    safe_print("Grok didn't respond in time; trying once more...")
                else:
                    safe_print("Grok sent back an empty or unreadable answer; asking once more...")
                continue
            if is_timeout(e):
                waited = getattr(e, "waited", None) or timeout
                raise GrokError(draft_timeout_message(task, int(waited), saved_summaries)) from e
            raise
    raise last or GrokError("Grok did not return a draft.")


def _summarize_one(book: Book, index: int, chapter, model: str, call, key):
    """One chapter digest, same cache shape as the draft review. Short call; retry once if empty."""
    from . import review as rv
    sys1 = "You are a careful continuity editor. Reply with ONLY a JSON object. Use only what the text says."
    prompt = (
        "Chapter %s: %s\n\n" % (index, chapter.title)
        + "Return JSON "
        + '{"events": [{"when": str, "what": str}], '
        + '"facts": [{"subject": str, "fact": str}], "open_threads": [str]}. '
        + "'when' is any time cue in the text (day, hour, season, 'two days later'). "
        + "Keep it under 15 items each.\n\n"
        + rv._digest_payload(chapter)
    )
    last = None
    for attempt in (1, 2):
        try:
            raw = invoke_call(call, [{"role": "system", "content": sys1}, {"role": "user", "content": prompt}],
                              model, key, task="review-digest", timeout=DEFAULT_TIMEOUT)
            data = parse_reply(raw) if isinstance(raw, str) else raw
            if isinstance(data, dict):
                return data
        except Exception as e:
            last = e
            if attempt == 1 and (is_timeout(e) or _emptyish(e)):
                if is_timeout(e):
                    safe_print("Grok didn't respond in time; trying once more...")
                else:
                    safe_print("Grok sent back an empty or unreadable answer; asking once more...")
                continue
            if is_timeout(e) or not _emptyish(e):
                raise
    if last:
        safe_print("Grok could not summarize chapter %s (%s); skipping it and going on." % (index, chapter.title))
    return {"events": [], "facts": [], "open_threads": []}

def _draft_digests(book: Book, chapters, model: str, call, key) -> tuple[list[str], int]:
    from . import review as rv
    n = len(chapters)
    held = [rv.load_cached_digest(book, c, model) for c in chapters]
    cached = sum(1 for d in held if d is not None)
    if cached:
        report_cache_use(cached, n)
    from . import progress as jobprog
    jobprog.set_phase("Summarizing chapters", [
        {"id": "ch-%s" % i, "label": "Chapter %s: %s" % (i, c.title), "kind": "chapter",
         "state": "done" if d is not None else "waiting",
         "expected": jobprog.expected("review-digest")}
        for i, (c, d) in enumerate(zip(chapters, held), 1)
    ])
    texts: list[str] = []
    for i, (c, d) in enumerate(zip(chapters, held), 1):
        if d is None:
            report_summarizing(i, n)
            with jobprog.track("ch-%s" % i, expected=jobprog.expected("review-digest")):
                d = _summarize_one(book, i, c, model, call, key)
            if isinstance(d, dict):
                rv.save_cached_digest(book, c, model, d)
        else:
            jobprog.set_state("ch-%s" % i, "done")
        texts.append(rv._format_digest(i, c, d if isinstance(d, dict) else {}))
    return texts, cached


def _draft_source(book: Book, task: str, chapters, model: str, call, key):
    """Excerpt for small books with no cache; chapter summaries (cached or new) otherwise."""
    n = len(chapters)
    from . import review as rv
    cached = sum(1 for c in chapters if rv.load_cached_digest(book, c, model) is not None) if chapters else 0
    if chapters and (cached or n > SYNTHESIS_BATCH):
        texts, cached_n = _draft_digests(book, chapters, model, call, key)
        return "\n".join(texts), texts, cached_n, "summaries"
    return manuscript_excerpt(book), None, 0, "manuscript"


def _draft_messages(book: Book, task: str, body: str, titles: list[str], *,
                    batch: tuple[int, int, int] | None = None, merge_parts: str | None = None) -> list[dict]:
    if task == "listing" and merge_parts is None and batch is None and not body.lstrip().startswith("Chapter "):
        return build_messages(book, body)
    system = _SYSTEM if task != "listing" else (
        "You are an editor helping an indie author prepare a Kindle Direct Publishing listing. "
        "Reply with ONLY a JSON object, no markdown fences. Use only facts found in the manuscript.")
    if merge_parts is not None:
        user = ("These are partial drafts from batches of chapters. Merge them into one JSON with the same keys. "
                "Deduplicate repeated names, places and terms. Keep chapter summaries in order.\n\n" + merge_parts)
        return [{"role": "system", "content": system}, {"role": "user", "content": user}]
    if task == "listing":
        ask = (
            "Return JSON with exactly these keys:\n"
            '  "description": back-cover style book description, 120-200 words, no spoilers for the ending;\n'
            '  "keywords": exactly 7 KDP keyword phrases (each under 50 characters);\n'
            '  "tagline": one punchy line under 12 words;\n'
            '  "short_blurb": 40-60 word back-cover blurb;\n'
            '  "characters": list of {"name": str, "description": str} (one sentence each, major characters only).'
        )
    elif task == "blurb":
        ask = ('Return JSON with keys: "back_cover": 150-200 word back-cover copy in present tense, no spoilers for the ending; '
               '"short_blurb": 40-60 words; "tagline": under 12 words; "hooks": list of 3 one-line hooks for ads or posts.')
    elif task == "synopsis":
        order = titles if not batch else titles[batch[0] - 1:batch[1]]
        ask = ('Return JSON with keys: "chapters": list of {"title": str, "summary": str} with exactly one entry per chapter, '
               "in this order: " + json.dumps(order) + ', each summary 1-2 sentences; '
               '"synopsis_short": about 150 words; "synopsis_full": 500-800 words for an agent or editor, '
               "including the ending.")
    elif task == "bible":
        ask = ('Return JSON with keys: "characters": list of {"name", "role", "description", "relationships"}; '
               '"places": list of {"name", "description"}; "terms": list of {"term", "definition"} (invented words, '
               'titles, magic, technology); "timeline": list of short strings in story order; '
               '"open_threads": list of unresolved questions or setups for a sequel.')
    else:
        raise GrokError(f"unknown Grok task {task!r}. Valid: {', '.join(TASKS)}")
    head = f"Book: {book.title} by {book.author}."
    if book.data.get("series"):
        head += f" Series: {book.data['series']}" + (f" #{book.data['number']}" if book.data.get("number") else "") + "."
    kind = "CHAPTER SUMMARIES" if body.lstrip().startswith("Chapter ") else "MANUSCRIPT"
    if batch:
        start, end, total = batch
        head += f" These notes cover chapters {start}-{end} of {total}."
    return [{"role": "system", "content": system},
            {"role": "user", "content": f"{head}\n\n{ask}\n\n{kind}:\n{body}"}]


def _merge_draft(task: str, parts: list[dict]) -> dict:
    if not parts:
        return {}
    if task == "bible":
        out: dict = {"characters": [], "places": [], "terms": [], "timeline": [], "open_threads": []}
        seen = {k: set() for k in ("characters", "places", "terms")}
        for part in parts:
            for key, ident in (("characters", "name"), ("places", "name"), ("terms", "term")):
                for item in part.get(key) or []:
                    if not isinstance(item, dict):
                        continue
                    name = str(item.get(ident, "")).strip().lower()
                    if name and name in seen[key]:
                        continue
                    if name:
                        seen[key].add(name)
                    out[key].append(item)
            out["timeline"].extend([x for x in (part.get("timeline") or []) if x])
            out["open_threads"].extend([x for x in (part.get("open_threads") or []) if x])
        return out
    if task == "synopsis":
        chapters: list = []
        for part in parts:
            chapters.extend([c for c in (part.get("chapters") or []) if isinstance(c, dict)])
        short = next((p.get("synopsis_short") for p in reversed(parts) if p.get("synopsis_short")), "")
        full = next((p.get("synopsis_full") for p in reversed(parts) if p.get("synopsis_full")), "")
        return {"chapters": chapters, "synopsis_short": short, "synopsis_full": full}
    return parts[-1]


def _run_draft(book: Book, task: str, out_path: str, model: str | None, call) -> str:
    if task not in TASKS:
        raise GrokError(f"unknown Grok task {task!r}. Valid: {', '.join(TASKS)}")
    call = call or call_api
    key = os.environ.get("XAI_API_KEY", "").strip()
    if not key:
        raise GrokError(NO_KEY_MSG)
    model = model or book.grok_model or os.environ.get("XAI_MODEL") or DEFAULT_MODEL
    chapters = load_chapters(book.chapters_dir, book.scene_break)
    titles = [c.title for c in chapters]
    timeout = api_timeout(book)
    if task == "listing":
        safe_print("Asking Grok for store listing copy...")
    else:
        safe_print(f"Asking Grok for {TASKS[task]}...")
    body, digests, cached, kind = _draft_source(book, task, chapters, model, call, key)
    saved = cached > 0 or kind == "summaries"
    label = DRAFT_STEP[task]
    n = len(digests or [])
    from . import progress as jobprog
    if digests is not None and n > SYNTHESIS_BATCH:
        batch_starts = list(range(0, n, SYNTHESIS_BATCH))
        steps = len(batch_starts) + 1
        jobprog.set_phase(label, [
            {"id": "draft-%s" % i, "label": "%s, step %s of %s" % (label, i, steps),
             "kind": "batch", "state": "waiting",
             "expected": jobprog.expected(task)}
            for i, start in enumerate(batch_starts, 1)
        ] + [{"id": "draft-merge", "label": "%s, step %s of %s" % (label, steps, steps),
              "kind": "step", "state": "waiting",
              "expected": jobprog.expected(task + "-merge")}])
        parts: list[dict] = []
        for i, start in enumerate(batch_starts, 1):
            end = min(start + SYNTHESIS_BATCH, n)
            report_step(label, i, steps)
            msgs = _draft_messages(book, task, "\n".join(digests[start:end]), titles,
                                   batch=(start + 1, end, n))
            with jobprog.track("draft-%s" % i, expected=jobprog.expected(task)):
                parts.append(_ask_draft(call, msgs, model, key, task=task, timeout=timeout,
                                        saved_summaries=saved))
        report_step(label, steps, steps)
        merge_body = "\n\n".join(
            f"Chapters {s + 1}-{min(s + SYNTHESIS_BATCH, n)}: " + json.dumps(part, ensure_ascii=False)
            for s, part in zip(batch_starts, parts)
        )
        msgs = _draft_messages(book, task, body, titles, merge_parts=merge_body)
        try:
            with jobprog.track("draft-merge", expected=jobprog.expected(task + "-merge")):
                data = _ask_draft(call, msgs, model, key, task=f"{task}-merge", timeout=timeout,
                                  saved_summaries=saved)
            # Keep batch chapter lists if the merge drops them.
            if task == "synopsis" and not data.get("chapters"):
                data = _merge_draft(task, parts + [data])
            elif task == "bible":
                data = _merge_draft(task, parts + [data])
        except Exception:
            jobprog.set_state("draft-merge", "done")
            data = _merge_draft(task, parts)
    else:
        report_step(label, 1, 1)
        jobprog.set_phase(label, [
            {"id": "draft-1", "label": label, "kind": "step", "state": "waiting",
             "expected": jobprog.expected(task)}
        ])
        if task == "listing" and kind == "manuscript":
            msgs = build_messages(book, body)
        elif kind == "manuscript" and task != "listing":
            msgs = task_messages(book, task, body, titles)
        else:
            msgs = _draft_messages(book, task, body, titles)
        with jobprog.track("draft-1", expected=jobprog.expected(task)):
            data = _ask_draft(call, msgs, model, key, task=task, timeout=timeout, saved_summaries=saved)
    text = render(book, data, model) if task == "listing" else render_task(book, task, data, model)
    out = out_path
    parent = os.path.dirname(os.path.abspath(out))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    report_written(out)
    return out


def run_task(book: Book, task: str, out_path: str | None = None, model: str | None = None, call=None) -> str:
    """Run one Grok helper and write a Markdown review file. Returns its path. Raises GrokError."""
    if task == "listing":
        return _run_draft(book, "listing", out_path or "grok-suggestions.md", model, call)
    if task not in TASKS:
        raise GrokError(f"unknown Grok task {task!r}. Valid: {', '.join(TASKS)}")
    out = out_path or str(book.base / "output" / f"grok-{task}.md")
    return _run_draft(book, task, out, model, call)
