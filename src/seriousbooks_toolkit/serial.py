"""Web-serial helpers: paste-ready chapter exports, a release scheduler with buffer tracking, .ics + checklist.

Never posts and never scrapes: you paste into each site's editor and use that site's own scheduler.
Platform facts below come from each platform's help pages (links in the README, checked Dec 2026).
Kindle Vella is deliberately not listed: Amazon closed it on 26 Feb 2025.
"""
from __future__ import annotations

import datetime as dt
import html
import re
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import Book, ConfigError
from .convert import Chapter, find_files, load_chapter, load_chapters, md_block

# fmt: html = clean HTML, txt = plain paragraphs, md = Markdown. notes_field: site has a separate author-note box.
PLATFORMS = {
    "royalroad": {"name": "Royal Road", "fmt": "html", "notes_field": True, "scheduler": "Chapter editor > Scheduled release (needs an approved story)",
                  "tip": "Use the editor's 'clean paste' option if paragraph spacing looks wrong."},
    "scribblehub": {"name": "Scribble Hub", "fmt": "txt", "notes_field": False, "scheduler": "Chapter scheduler (timezone selectable in the scheduler)",
                    "tip": "The editor has no HTML source mode; right-click > Paste if Ctrl+V is blocked. New novels wait for approval."},
    "wattpad": {"name": "Wattpad", "fmt": "txt", "notes_field": False, "scheduler": "Web only: Publish > Schedule to publish later (up to 1 year ahead, 15 min minimum)",
                "tip": "Scheduled time uses your device's timezone."},
    "inkitt": {"name": "Inkitt", "fmt": "txt", "notes_field": False, "scheduler": "Story editor > Schedule Manager (interval, days, time), then add chapters to the schedule",
               "tip": "Adding chapters to a schedule is a separate step from creating the schedule."},
    "ao3": {"name": "AO3", "fmt": "html", "notes_field": True, "scheduler": "No chapter scheduler found in AO3's docs; post manually or keep as a draft",
            "tip": "AO3 is strictly non-commercial: do not link to Patreon, Ko-fi or stores in notes."},
    "webnovel": {"name": "Webnovel", "fmt": "txt", "notes_field": False, "scheduler": "Not verified; check Webnovel's creator documentation",
                 "tip": "Requirements and contracts vary; confirm in the creator portal."},
    "tapas": {"name": "Tapas", "fmt": "txt", "notes_field": False, "scheduler": "Check Tapas' creator tools",
              "tip": "Reported to be closing March 31, 2027; confirm before investing time."},
    "substack": {"name": "Substack", "fmt": "html", "notes_field": False, "scheduler": "Web only: Continue > Schedule time to email and publish (up to 3 months ahead)",
                 "tip": "Posts publish in your device's timezone."},
    "patreon": {"name": "Patreon", "fmt": "html", "notes_field": False, "scheduler": "Create > Post > Set publish date, then Schedule",
                "tip": "Turn off member notifications per post if you do not want an email."},
}
DAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
ESC = html.escape


def cfg(book: Book) -> dict:
    return book.data.get("serial") or {}


def _note(book: Book, ch: Chapter, idx: int, which: str) -> str:
    c = cfg(book)
    per = (c.get("notes") or {}).get(idx) or (c.get("notes") or {}).get(str(idx)) or {}
    if per.get(which):
        return str(per[which]).strip()
    if ch.source:  # notes/<chapter-stem>.pre.md|post.md next to the book
        f = book.base / "notes" / f"{ch.source.stem}.{which}.md"
        if f.is_file():
            return f.read_text(encoding="utf-8").strip()
    return str(c.get(f"default_{which}_note") or "").strip()


def render_chapter(book: Book, ch: Chapter, idx: int, platform: str, fmt: str | None = None) -> dict:
    """Returns {'body': str, 'pre': str, 'post': str, 'ext': str} for one chapter.

    LitRPG boxes (see statbox.py) come out as a colour table on Royal Road, a block quote on other
    HTML sites, and a few bracketed lines in plain text."""
    from . import statbox as sx
    from . import storyblocks as sb
    spec = PLATFORMS[platform]
    fmt = fmt or spec["fmt"]
    pre, post = _note(book, ch, idx, "pre"), _note(book, ch, idx, "post")
    body_html = ch.body.replace("<p class=\"sb\">", "<p style=\"text-align:center\">")
    plain_html = sb.transform_stories(sx.transform_boxes(body_html, sx.to_text_block), sb.to_text_block)   # boxes as plain lines
    if fmt == "html":
        if platform == "royalroad":
            box = lambda b: sx.to_royalroad_html(b, book.rr_box_width, book.box_style, book.box_styles)  # noqa: E731
        else:
            box = sx.to_quote_html
        body = sx.transform_boxes(body_html, box)
        body = sb.transform_stories(body, (lambda s: sb.to_royalroad_html(s, book.rr_box_width, book.box_styles)) if platform == "royalroad" else sb.to_quote_html)
        wrap = lambda n: f"<blockquote><p><em>{ESC(n)}</em></p></blockquote>"  # noqa: E731
    else:
        text = re.sub(r"</p>\s*", "\n\n", re.sub(r"<br\s*/?>", "\n", plain_html))
        text = html.unescape(re.sub(r"<[^>]+>", "", text)).strip()
        if fmt == "md":
            text = re.sub(r"<em>(.*?)</em>", r"*\1*", text)
        body = text + "\n"
        wrap = lambda n: n  # noqa: E731
    plain_body = body
    if fmt == "html":
        plain_body = plain_html
    if not spec["notes_field"]:
        sep = "\n" if fmt == "html" else "\n\n---\n\n"
        if pre:
            body = wrap(pre) + sep + body
            plain_body = wrap(pre) + sep + plain_body
        if post:
            body = body + sep + wrap(post)
            plain_body = plain_body + sep + wrap(post)
    return {"body": body, "plain": body if fmt != "html" else html_to_plain(plain_body),
            "pre": pre if spec["notes_field"] else "", "post": post if spec["notes_field"] else "",
            "ext": {"html": ".html", "txt": ".txt", "md": ".md"}[fmt]}


def html_to_plain(body: str) -> str:
    """Plain-text fallback of a paste-ready HTML chapter."""
    text = re.sub(r"</p>\s*", "\n\n", re.sub(r"<br\s*/?>", "\n", body))
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip() + "\n"


def paste_pack(book: Book, platform: str) -> dict:
    """GUI payload: paste-ready title, body and author notes for every chapter. Never posts."""
    if platform not in PLATFORMS:
        raise ConfigError(f"unknown platform {platform!r}; choose from {', '.join(PLATFORMS)}")
    spec = PLATFORMS[platform]
    chs = load_chapters(book.chapters_dir, book.scene_break)
    chapters = []
    for i, ch in enumerate(chs, 1):
        r = render_chapter(book, ch, i, platform)
        row = {
            "index": i, "title": ch.title, "body": r["body"], "plain": r["plain"],
            "pre": r["pre"], "post": r["post"], "fmt": spec["fmt"],
        }
        if spec["fmt"] == "html":
            from .rrpreview import sanitize
            row["preview_notes"] = len(sanitize(r["body"])[1])
        chapters.append(row)
    platforms = [{"id": k, "name": v["name"], "fmt": v["fmt"], "notes_field": v["notes_field"],
                  "tip": v["tip"], "scheduler": v["scheduler"]} for k, v in PLATFORMS.items()]
    return {"platform": platform, "name": spec["name"], "fmt": spec["fmt"],
            "notes_field": spec["notes_field"], "tip": spec["tip"], "scheduler": spec["scheduler"],
            "platforms": platforms, "chapters": chapters}


def rr_preview(book: Book, index: int, platform: str = "royalroad") -> dict:
    """What chapter `index` (1-based) looks like on Royal Road after its cleaner: light and dark pages, and the
    list of things the cleaner would remove or change. Same HTML as the Copy button."""
    from . import rrpreview as rp
    if platform not in PLATFORMS:
        raise ConfigError(f"unknown platform {platform!r}; choose from {', '.join(PLATFORMS)}")
    chs = load_chapters(book.chapters_dir, book.scene_break)
    if not 1 <= index <= len(chs):
        raise ConfigError(f"chapter number out of range 1-{len(chs)}: {index}")
    ch = chs[index - 1]
    r = render_chapter(book, ch, index, platform, "html")
    clean, flags = rp.sanitize(r["body"])
    pre, post = r["pre"], r["post"]
    if not PLATFORMS[platform]["notes_field"]:
        pre = post = ""     # notes were already folded into the body
    return {"index": index, "title": ch.title, "platform": platform, "flags": flags, "html": clean,
            "light": rp.preview_document(clean, ch.title, "light", pre, post),
            "dark": rp.preview_document(clean, ch.title, "dark", pre, post)}


def parse_range(spec: str | None, n: int) -> list[int]:
    if not spec:
        return list(range(1, n + 1))
    out: list[int] = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += range(int(a), int(b or a) + 1)
    bad = [i for i in out if not 1 <= i <= n]
    if bad:
        raise ConfigError(f"chapter numbers out of range 1-{n}: {bad}")
    return out


def export_platform(book: Book, platform: str, out_dir: Path, chapters: str | None = None, fmt: str | None = None) -> list[Path]:
    if platform not in PLATFORMS:
        raise ConfigError(f"unknown platform {platform!r}; choose from {', '.join(PLATFORMS)}")
    chs = load_chapters(book.chapters_dir, book.scene_break)
    d = out_dir / platform
    d.mkdir(parents=True, exist_ok=True)
    files = []
    for i in parse_range(chapters, len(chs)):
        ch = chs[i - 1]
        r = render_chapter(book, ch, i, platform, fmt)
        slug = re.sub(r"[^a-z0-9]+", "-", ch.title.lower()).strip("-") or f"chapter-{i}"
        base = f"{i:03d}_{slug}"
        (d / f"{base}{r['ext']}").write_text(r["body"], encoding="utf-8")
        files.append(d / f"{base}{r['ext']}")
        for which in ("pre", "post"):
            if r[which]:
                p = d / f"{base}.note-{which}.txt"
                p.write_text(r[which] + "\n", encoding="utf-8")
                files.append(p)
    return files


# ---- scheduling ---------------------------------------------------------------
def release_plan(book: Book, today: dt.date | None = None) -> dict:
    c = cfg(book)
    s = c.get("schedule") or {}
    try:
        tz = ZoneInfo(str(s.get("timezone") or "UTC"))
    except Exception as e:  # noqa: BLE001
        raise ConfigError(f"serial.schedule.timezone is not a valid timezone: {s.get('timezone')}") from e
    days = [DAYS[str(d).lower()[:3]] for d in s.get("days") or ["mon", "wed", "fri"] if str(d).lower()[:3] in DAYS]
    if not days:
        raise ConfigError("serial.schedule.days must be like [mon, wed, fri]")
    hh, mm = (int(x) for x in str(s.get("time") or "09:00").split(":"))
    per = int(s.get("per_release") or 1)
    start = s.get("start")
    start = start if isinstance(start, dt.date) else dt.date.fromisoformat(str(start)) if start else (today or dt.date.today())
    released = int(c.get("released") or 0)           # chapters already live on the site
    on_site = int(c.get("scheduled_on_site") or 0)   # chapters you already scheduled inside the site
    total = len(find_files(book.chapters_dir))
    today = today or dt.date.today()
    slots, day = [], start
    nxt = released + 1
    while nxt <= total and len(slots) < 400:
        if day.weekday() in days:
            slots.append((day, list(range(nxt, min(nxt + per, total + 1)))))
            nxt += per
        day += dt.timedelta(days=1)
    releases = [{"when": dt.datetime(d.year, d.month, d.day, hh, mm, tzinfo=tz), "chapters": cs} for d, cs in slots]
    future = [r for r in releases if r["when"].date() >= today]
    warn_at = int(c.get("buffer_warn") or 3)
    ready_unreleased = total - released
    msgs = []
    if len(future) < warn_at:
        msgs.append(f"Low buffer: only {len(future)} release(s) left from drafted chapters (warning threshold {warn_at}). Write more chapters.")
    if on_site < min(len(future), warn_at) and on_site < ready_unreleased:
        msgs.append(f"Only {on_site} chapter(s) scheduled inside the site(s); paste and schedule more.")
    return {"releases": releases, "total": total, "released": released, "on_site": on_site, "ready_unreleased": ready_unreleased,
            "future": len(future), "warnings": msgs, "tz": tz, "time": f"{hh:02d}:{mm:02d}"}


def ics(book: Book, plan: dict, chs: list[Chapter]) -> str:
    def fmt(d):  # UTC form, no VTIMEZONE needed
        return d.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//seriousbooks-toolkit//serial//EN", "CALSCALE:GREGORIAN"]
    for r in plan["releases"]:
        names = ", ".join(f"Ch {n}: {chs[n - 1].title}" for n in r["chapters"] if n <= len(chs))
        lines += ["BEGIN:VEVENT", f"UID:{book.title.lower().replace(' ', '-')}-ch{r['chapters'][0]}@seriousbooks-toolkit",
                  f"DTSTAMP:{now}", f"DTSTART:{fmt(r['when'])}", f"DTEND:{fmt(r['when'] + dt.timedelta(minutes=30))}",
                  f"SUMMARY:Release: {book.title} ({names})".replace(",", "\\,"),
                  "DESCRIPTION:Paste and schedule using each site's own scheduler. Never auto-posted.".replace(",", "\\,"),
                  "END:VEVENT"]
    return "\r\n".join(lines + ["END:VCALENDAR", ""])


CHECKLIST = ["Chapter proofread; title and number correct", "Exported with `seriousbooks serial export` for each platform",
             "Author notes added (pre/post) and links checked against each site's rules",
             "Pasted into the site editor and previewed (spacing, italics, scene breaks)",
             "Release scheduled in the site's own scheduler (time and timezone checked)",
             "Social post/announcement ready (`seriousbooks social`)", "Next chapter drafted (buffer still above threshold)"]


def schedule_report(book: Book, plan: dict, chs: list[Chapter]) -> str:
    c = cfg(book)
    plats = [p for p in (c.get("platforms") or {}) if p in PLATFORMS] or []
    out = [f"# Release schedule: {book.title}", "",
           f"- Chapters drafted: {plan['total']}", f"- Already live: {plan['released']}",
           f"- Drafted but not live (buffer): {plan['ready_unreleased']}", f"- Scheduled inside sites: {plan['on_site']}",
           f"- Releases still planned: {plan['future']}", f"- Slot time: {plan['time']} {plan['tz'].key}", ""]
    out += [f"> WARNING: {m}" for m in plan["warnings"]] + ([""] if plan["warnings"] else [])
    out += ["## Platforms", ""]
    for p in plats or ["royalroad"]:
        s = PLATFORMS[p]
        u = (c.get("platforms", {}).get(p) or {}).get("url", "")
        out += [f"- **{s['name']}** {u}: {s['scheduler']}. {s['tip']}"]
    out += ["", "## Plan", "", "| Date | Chapters |", "|---|---|"]
    for r in plan["releases"][:60]:
        names = "; ".join(f"{n}. {chs[n - 1].title}" for n in r["chapters"] if n <= len(chs))
        out.append(f"| {r['when'].strftime('%a %Y-%m-%d %H:%M %Z')} | {names} |")
    out += ["", "## Per-release checklist", ""] + [f"- [ ] {x}" for x in CHECKLIST]
    return "\n".join(out) + "\n"


def write_schedule(book: Book, out_dir: Path, today: dt.date | None = None) -> dict:
    chs = load_chapters(book.chapters_dir, book.scene_break)
    plan = release_plan(book, today)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "schedule.md").write_text(schedule_report(book, plan, chs), encoding="utf-8")
    (out_dir / "schedule.ics").write_text(ics(book, plan, chs), encoding="utf-8", newline="")
    return {"plan": plan, "md": out_dir / "schedule.md", "ics": out_dir / "schedule.ics"}
