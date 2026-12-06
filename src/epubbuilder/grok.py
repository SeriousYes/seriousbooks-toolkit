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
