"""Reusable author profile (legal name, pen name, license, links) that new books inherit.

Stored at ~/.config/seriousbooks-toolkit/author.yaml (override the folder with SERIOUSBOOKS_CONFIG_DIR).
Per-book config always wins. No secrets belong here; API keys stay in environment variables.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import yaml

LICENSES = {  # id: (label, copyright-page line)
    "all-rights-reserved": ("All Rights Reserved", "All rights reserved. No part of this book may be reproduced, stored in a retrieval system, or transmitted in any form or by any means, electronic, mechanical, photocopying, recording, or otherwise, without the prior written permission of the author, except for brief quotations used in a book review or as permitted by copyright law."),
    "cc-by": ("CC BY 4.0", "Licensed under Creative Commons Attribution 4.0 International (CC BY 4.0). https://creativecommons.org/licenses/by/4.0/"),
    "cc-by-sa": ("CC BY-SA 4.0", "Licensed under Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0). https://creativecommons.org/licenses/by-sa/4.0/"),
    "cc-by-nc": ("CC BY-NC 4.0", "Licensed under Creative Commons Attribution-NonCommercial 4.0 International (CC BY-NC 4.0). https://creativecommons.org/licenses/by-nc/4.0/"),
    "cc-by-nc-nd": ("CC BY-NC-ND 4.0", "Licensed under Creative Commons Attribution-NonCommercial-NoDerivatives 4.0 International (CC BY-NC-ND 4.0). https://creativecommons.org/licenses/by-nc-nd/4.0/"),
    "cc0": ("CC0 / Public Domain", "Dedicated to the public domain under CC0 1.0 Universal. https://creativecommons.org/publicdomain/zero/1.0/"),
}
PLATFORMS = {  # id: (label, url prefix used when the author gives only a handle)
    "instagram": ("Instagram", "https://www.instagram.com/"),
    "x": ("X", "https://x.com/"),
    "tiktok": ("TikTok", "https://www.tiktok.com/@"),
    "facebook": ("Facebook", "https://www.facebook.com/"),
    "threads": ("Threads", "https://www.threads.net/@"),
    "bluesky": ("Bluesky", "https://bsky.app/profile/"),
    "youtube": ("YouTube", "https://www.youtube.com/@"),
    "goodreads": ("Goodreads", "https://www.goodreads.com/"),
    "amazon": ("Amazon Author Page", "https://www.amazon.com/"),
    "bookbub": ("BookBub", "https://www.bookbub.com/profile/"),
    "royalroad": ("Royal Road", "https://www.royalroad.com/profile/"),
    "patreon": ("Patreon", "https://www.patreon.com/"),
}


def config_dir() -> Path:
    return Path(os.environ.get("SERIOUSBOOKS_CONFIG_DIR") or Path.home() / ".config" / "seriousbooks-toolkit")



def toolkit_home() -> Path:
    """Folder where books and the default master live.

    ``SERIOUSBOOKS_HOME``, then ``home:`` in the setup profile, then ``~/seriousbooks``.
    """
    env = os.environ.get("SERIOUSBOOKS_HOME")
    if env:
        return Path(env).expanduser().resolve()
    home = load_profile().get("home")
    if home:
        return Path(str(home)).expanduser().resolve()
    return (Path.home() / "seriousbooks").expanduser().resolve()


def book_slug(title: str) -> str:
    """A filesystem-friendly folder name from a book title."""
    slug = re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")
    return slug or "new-book"


def profile_path() -> Path:
    return config_dir() / "author.yaml"


def load_profile() -> dict:
    p = profile_path()
    if p.is_file():
        d = yaml.safe_load(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    return {}


def save_profile(data: dict) -> Path:
    p = profile_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# SeriousBooks Toolkit author profile (inherited by new books; book.yaml overrides)\n"
                 + yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return p


def social_url(platform: str, value: str) -> str:
    value = value.strip()
    if value.startswith("http"):
        return value
    return PLATFORMS[platform][1] + value.lstrip("@/")


def _url_key(url: str) -> str:
    """Canonical form for comparing links: trim whitespace and a trailing slash, ignore case."""
    return (url or "").strip().rstrip("/").lower()


def dedupe_links(items: list) -> list:
    """Keep the first occurrence of each URL, preserving order. Accepts dicts with 'url' or (label, url) tuples."""
    seen: set[str] = set()
    out = []
    for it in items:
        if isinstance(it, dict):
            url = str(it.get("url") or "")
        elif isinstance(it, (tuple, list)) and len(it) >= 2:
            url = str(it[1])
        else:
            url = str(it)
        key = _url_key(url)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out


def author_links(profile: dict) -> list[dict]:
    links = []
    if profile.get("website"):
        links.append({"label": "Author website", "url": profile["website"]})
    for k, v in (profile.get("social") or {}).items():
        if k in PLATFORMS and v:
            links.append({"label": PLATFORMS[k][0], "url": social_url(k, str(v))})
    for c in profile.get("custom_links") or []:
        if isinstance(c, dict) and c.get("url"):
            links.append({"label": c.get("label") or c["url"], "url": c["url"]})
    return dedupe_links(links)


def apply_profile(data: dict, profile: dict) -> dict:
    """Fill gaps in a book's config from the author profile. Book values win."""
    if not profile:
        return data
    d = dict(data)
    pen, legal = profile.get("pen_name"), profile.get("legal_name")
    if not d.get("author"):
        d["author"] = pen or legal or ""
    cr = d.get("copyright")
    cr = {"lines": [cr]} if isinstance(cr, str) else dict(cr or {})
    if not cr.get("holder"):
        who = profile.get("copyright_name") or ("legal" if legal else "pen")
        holder = legal if who == "legal" and legal else (pen or legal)
        if holder:
            cr["holder"] = holder
    if not cr.get("license") and profile.get("license"):
        cr["license"] = profile["license"]
    if not cr.get("license_text") and profile.get("license_text") and cr.get("license") == profile.get("license"):
        cr["license_text"] = profile["license_text"]
    d["copyright"] = cr
    if not d.get("author_links"):
        links = author_links(profile)
        if links:
            d["author_links"] = links
    if profile.get("ai_disclosure") and not d.get("ai_disclosure"):
        d["ai_disclosure"] = dict(profile["ai_disclosure"])
    elif profile.get("ai_disclosure") and isinstance(d.get("ai_disclosure"), dict):
        d["ai_disclosure"] = {**profile["ai_disclosure"], **d["ai_disclosure"]}
    if not d.get("newsletter_url") and profile.get("newsletter"):
        d["newsletter_url"] = profile["newsletter"]
    return d


def run_wizard(ask=input, existing: dict | None = None, say=print) -> dict:
    """Interactive questions. `ask(prompt) -> str`; blank keeps the current value."""
    p = dict(existing or {})

    def q(key, prompt, hint=""):
        cur = p.get(key, "")
        a = ask(f"{prompt}{f' ({hint})' if hint else ''}{f' [{cur}]' if cur else ''}: ").strip()
        if a:
            p[key] = a
        return p.get(key, "")
    say("Author profile setup. Press Enter to keep the value in [brackets] or skip.")
    q("legal_name", "Legal author name")
    q("pen_name", "Pen name used on your books", "blank = use legal name")
    if p.get("legal_name") and p.get("pen_name") and p["legal_name"] != p["pen_name"]:
        a = ask("Name on the copyright page: [l]egal or [p]en? [l]: ").strip().lower()
        p["copyright_name"] = "pen" if a.startswith("p") else "legal"
    say("Copyright / license:")
    ids = list(LICENSES) + ["custom"]
    for i, k in enumerate(ids, 1):
        say(f"  {i}. {LICENSES[k][0] if k in LICENSES else 'Custom text'}")
    a = ask(f"Choose 1-{len(ids)} [1]: ").strip()
    choice = ids[int(a) - 1] if a.isdigit() and 1 <= int(a) <= len(ids) else (p.get("license") or ids[0])
    p["license"] = choice
    if choice == "custom":
        p["license_text"] = ask("Custom copyright wording: ").strip() or p.get("license_text", "")
    q("website", "Website URL")
    q("newsletter", "Newsletter URL (KDP may reject links to sign-up forms; see README)")
    soc = dict(p.get("social") or {})
    say("Social links: handle or full URL, Enter to skip.")
    for k, (label, _) in PLATFORMS.items():
        cur = soc.get(k, "")
        a = ask(f"  {label}{f' [{cur}]' if cur else ''}: ").strip()
        if a:
            soc[k] = a
    p["social"] = soc
    custom = []
    while True:
        a = ask("  Custom link as 'Label=https://...' (Enter to finish): ").strip()
        if not a or "=" not in a:
            break
        lab, url = a.split("=", 1)
        custom.append({"label": lab.strip(), "url": url.strip()})
    if custom:
        p["custom_links"] = custom
    from .aidisclosure import wizard
    ai = wizard(ask, say, p.get("ai_disclosure"))
    if ai:
        p["ai_disclosure"] = ai
    return p
