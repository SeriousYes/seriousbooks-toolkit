"""Optional: draft a description, 7 KDP keywords and a character list with the xAI API.

OpenAI-compatible endpoint (https://api.x.ai/v1). Key comes from XAI_API_KEY only.
Nothing here edits your book or config: it writes a review file for you to read.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

from .config import Book
from .convert import load_chapters

BASE_URL = "https://api.x.ai/v1"
DEFAULT_MODEL = "grok-4.7"
MAX_CHARS = 60_000  # manuscript text sent to the API; long books are sampled evenly

NO_KEY_MSG = ("XAI_API_KEY is not set, so the Grok feature is skipped.\n"
              "Get a key at https://console.x.ai, then run:  export XAI_API_KEY=...\n"
              "(The EPUB build itself never needs a key.)")


class GrokError(Exception):
    pass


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
             timeout: int = 300) -> str:
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps({"model": model, "messages": messages, "temperature": 0.4}).encode(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
            return json.load(r)["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        raise GrokError(f"xAI API error {e.code}: {e.read().decode(errors='replace')[:300]}") from e
    except (urllib.error.URLError, KeyError, ValueError) as e:
        raise GrokError(f"xAI API request failed: {e}") from e


def parse_reply(text: str) -> dict:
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


def run(book: Book, out_path: str, model: str | None = None, call=call_api) -> str:
    """Returns the output path. Raises GrokError (including when no key is set)."""
    key = os.environ.get("XAI_API_KEY", "").strip()
    if not key:
        raise GrokError(NO_KEY_MSG)
    model = model or book.grok_model or os.environ.get("XAI_MODEL") or DEFAULT_MODEL
    reply = call(build_messages(book, manuscript_excerpt(book)), model, key)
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


def run_task(book: Book, task: str, out_path: str | None = None, model: str | None = None, call=call_api) -> str:
    """Run one Grok helper and write a Markdown review file. Returns its path. Raises GrokError."""
    if task == "listing":
        return run(book, out_path or "grok-suggestions.md", model, call)
    if task not in TASKS:
        raise GrokError(f"unknown Grok task {task!r}. Valid: {', '.join(TASKS)}")
    key = os.environ.get("XAI_API_KEY", "").strip()
    if not key:
        raise GrokError(NO_KEY_MSG)
    model = model or book.grok_model or os.environ.get("XAI_MODEL") or DEFAULT_MODEL
    titles = [c.title for c in load_chapters(book.chapters_dir, book.scene_break)]
    reply = call(task_messages(book, task, manuscript_excerpt(book), titles), model, key)
    text = render_task(book, task, parse_reply(reply), model)
    out = out_path or str(book.base / "output" / f"grok-{task}.md")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    return out
