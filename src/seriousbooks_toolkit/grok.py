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
PROGRESS_EVERY = 30  # seconds between "still working..." lines on streamed calls
SYNTHESIS_BATCH = 12  # chapters per continuity batch before a merge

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


def _read_sse(resp) -> str:
    """Collect `delta.content` from an OpenAI-compatible SSE stream. Ignores reasoning tokens."""
    chunks: list[str] = []
    readline = getattr(resp, "readline", None)
    if not callable(readline):
        raw = resp.read()
        text = _decode_line(raw)
        return _parse_sse_body(text)
    while True:
        line = readline()
        if not line:
            break
        piece = _sse_content(_decode_line(line))
        if piece is _SSE_DONE:
            break
        if piece:
            chunks.append(piece)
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
             stream: bool = False, progress_every: int | None = None) -> str:
    payload = {"model": model, "messages": messages, "temperature": 0.4}
    if stream:
        payload["stream"] = True
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"})
    status = None
    meta: dict = {}
    t0 = time.monotonic()
    if progress_every is None:
        progress_every = PROGRESS_EVERY if stream else 0
    stop = threading.Event()
    if progress_every and progress_every > 0:
        def heartbeat() -> None:
            while not stop.wait(progress_every):
                safe_print(f"still working... ({int(time.monotonic() - t0)}s)")
        threading.Thread(target=heartbeat, daemon=True, name="grok-progress").start()
    try:
        try:
            with _urlopen(req, timeout=timeout, retries=retries) as r:
                status = getattr(r, "status", None) or getattr(r, "code", None) or 200
                if stream:
                    out = _read_sse(r)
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
            diaglog.grok_call(model=model, task=task, duration=time.monotonic() - t0, http_status=status,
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
    call = call or call_api
    key = os.environ.get("XAI_API_KEY", "").strip()
    if not key:
        raise GrokError(NO_KEY_MSG)
    model = model or book.grok_model or os.environ.get("XAI_MODEL") or DEFAULT_MODEL
    safe_print("Asking Grok for store listing copy...")
    reply = call(build_messages(book, manuscript_excerpt(book)), model, key, task="listing")
    text = render(book, parse_reply(reply), model)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(text)
    return out_path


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


def run_task(book: Book, task: str, out_path: str | None = None, model: str | None = None, call=None) -> str:
    """Run one Grok helper and write a Markdown review file. Returns its path. Raises GrokError."""
    if task == "listing":
        return run(book, out_path or "grok-suggestions.md", model, call or call_api)
    if task not in TASKS:
        raise GrokError(f"unknown Grok task {task!r}. Valid: {', '.join(TASKS)}")
    call = call or call_api
    key = os.environ.get("XAI_API_KEY", "").strip()
    if not key:
        raise GrokError(NO_KEY_MSG)
    model = model or book.grok_model or os.environ.get("XAI_MODEL") or DEFAULT_MODEL
    titles = [c.title for c in load_chapters(book.chapters_dir, book.scene_break)]
    safe_print(f"Asking Grok for {TASKS[task]}...")
    reply = call(task_messages(book, task, manuscript_excerpt(book), titles), model, key, task=task)
    text = render_task(book, task, parse_reply(reply), model)
    out = out_path or str(book.base / "output" / f"grok-{task}.md")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    return out
