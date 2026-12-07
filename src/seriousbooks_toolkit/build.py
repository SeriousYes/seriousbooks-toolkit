"""Assemble the EPUB3 package: NCX + nav.xhtml + a visible Contents page in the spine."""
from __future__ import annotations

import datetime
import re
import zipfile
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from .config import Book, ConfigError
from .convert import Chapter, esc, find_files, find_one, load_chapter, load_chapters, md_block, xml_safe

MEDIA = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif"}
NS = 'xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"'

# id -> (default title, epub:type, listed in Contents, has <h1>)
TEXT_SECTIONS = {
    "dedication": ("Dedication", "dedication", False, False),
    "epigraph": ("Epigraph", "epigraph", False, False),
    "foreword": ("Foreword", "foreword", True, True),
    "preface": ("Preface", "preface", True, True),
    "afterword": ("Afterword", "afterword", True, True),
    "authors_note": ("Author's Note", "afterword", True, True),
    "acknowledgments": ("Acknowledgments", "acknowledgments", True, True),
    "about_author": ("About the Author", "backmatter", True, True),
    "sneak_peek": ("Sneak Peek", "backmatter", True, True),
}
PAGE_ALIASES = {"about_author": ("about-the-author", "about-author"), "authors_note": ("author-note", "authors-note")}
REFERENCE = {  # author-side sections, sourced from reference/
    "world_bible": "World Bible",
    "outline": "Outline",
    "questions": "Questions and Open Issues",
    "author_dramatis": "Author's Dramatis Personae",
    "build_outs": "Build-Outs",
}
DEFAULT_ORDER = [
    "cover", "praise", "title_page", "copyright", "ai_disclosure", "dedication", "epigraph", "contents", "foreword", "preface", "maps",
    "chapters",
    "afterword", "authors_note", "acknowledgments", "dramatis_personae", "glossary", "about_author",
    "also_by", "sneak_peek", "author_links",
    *REFERENCE,
]


@dataclass
class Page:
    id: str
    fn: str
    title: str
    body: str
    in_toc: bool = True


@dataclass
class BuildResult:
    path: Path
    warnings: list = field(default_factory=list)
    pages: list = field(default_factory=list)


class Assets:
    """Images referenced from pages, copied into the EPUB as images/imgNNN.ext (optionally optimized to RGB JPEG)."""

    def __init__(self, opts: dict | None = None, alts: dict | None = None):
        self.opts = opts or {"optimize": False}
        self.alts = alts or {}
        self.files: dict[Path, str] = {}

    def add(self, path: Path) -> str:
        path = path.resolve()
        if path.suffix.lower() not in MEDIA:
            raise ConfigError(f"unsupported image type (use jpg/png/gif): {path}")
        if not path.is_file():
            raise ConfigError(f"image not found: {path}")
        if path not in self.files:
            ext = ".jpg" if self.opts.get("optimize") and path.suffix.lower() != ".gif" else path.suffix.lower().replace(".jpeg", ".jpg")
            self.files[path] = f"images/img{len(self.files) + 1:03d}{ext}"
        return self.files[path]

    def data(self, path: Path) -> bytes:
        raw = path.read_bytes()
        if self.files[path].endswith(".jpg") and self.opts.get("optimize"):
            from .images import to_jpeg
            return to_jpeg(raw, self.opts["max_width"], self.opts["max_height"], self.opts["quality"])
        return raw

    def rewrite(self, body: str, base_dir: Path) -> str:
        def sub(m):
            tag, src = m.group(0), m.group(2)
            if re.match(r"^(https?:|data:)", src):
                return tag
            p = base_dir / src
            new = m.group(1) + self.add(p) + '"'
            alt = self.alts.get(p.name)
            if alt:
                new = re.sub(r'\balt="[^"]*"', "", new)
                tag = re.sub(r'\balt="[^"]*"', "", tag)
                return new.replace("<img ", f'<img alt="{esc(str(alt))}" ', 1) + tag[m.end(2) - m.start(0) + 1:]
            return new + tag[m.end(2) - m.start(0) + 1:]
        return re.sub(r'(<img\b[^>]*?\bsrc=")([^"]+)"[^>]*', sub, body)


def _page(title: str, body: str, lang: str) -> str:
    return ('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
            f'<html {NS} xml:lang="{lang}" lang="{lang}"><head><title>{esc(title)}</title>'
            '<link rel="stylesheet" type="text/css" href="style.css"/></head>'
            f'<body>{body}</body></html>\n')


def _inline(text: str) -> str:
    """Tiny markdown for list-item text: **bold**, *italic*, [label](url)."""
    t = esc(text)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    return re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", t)


_COPYRIGHT_LINE = re.compile(r"^\s*(copyright\s*(\(c\)|&copy;|&#169;|\u00a9)?|\(c\)|\u00a9)\s*(\(c\)|\u00a9)?\s*\d{4}", re.I)


def _has_copyright_line(text: str) -> bool:
    """True when custom wording already starts with 'Copyright (c) YEAR Name', so we must not print it twice."""
    return bool(_COPYRIGHT_LINE.match(text))


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def normalize_also_by(raw) -> list[dict]:
    """Flatten an Also By list into dicts with title and optional series/number/url/description/status.

    Accepted shapes (all can be mixed in one list):
      - "Title"                                  a bare title
      - {title, series?, number?, url?, ...}     one book (series per entry)
      - {series: "Name", books: [...]}           a series group; books are strings or dicts
    The whole value may also be a mapping with `items` (or `books`) holding such a list.
    """
    if isinstance(raw, dict):
        raw = raw.get("items") if raw.get("items") is not None else raw.get("books", [])
    out: list[dict] = []

    def one(e, series=""):
        e = {"title": e} if isinstance(e, str) else e
        if not isinstance(e, dict) or not e.get("title"):
            raise ConfigError("each also_by entry needs a 'title'")
        d = {k: str(v) for k, v in e.items() if v is not None}
        if series and not d.get("series"):
            d["series"] = series
        out.append(d)

    for e in raw or []:
        if isinstance(e, dict) and "books" in e and "title" not in e:
            for bk in e.get("books") or []:
                one(bk, str(e.get("series") or e.get("name") or ""))
        else:
            one(e)
    return out


def _title_forms(title: str, subtitle: str = "") -> set[str]:
    """Normalised full titles: the title itself, and title plus subtitle when a subtitle is given."""
    forms = {_norm(title)}
    if subtitle:
        forms.add(_norm(f"{title} {subtitle}"))
        forms.add(_norm(f"{title}: {subtitle}"))
    forms.discard("")
    return forms


def _colon_parts(title: str) -> tuple[str, str]:
    """(part before the first colon, part after), each normalised; empty strings when that part is missing."""
    if ":" not in title:
        return _norm(title), ""
    before, after = title.split(":", 1)
    return _norm(before), _norm(after)


def unique_colon_parts(titles: list[str]) -> dict[str, str]:
    """Map a unique before- or after-colon part to the normalised full title it belongs to.

    A part that appears on more than one title is not unique (a shared subtitle, for example)
    and is omitted, so it can never be used as a matching key.
    """
    owners: dict[str, set[str]] = {}
    for t in titles:
        full = _norm(t)
        if not full:
            continue
        before, after = _colon_parts(t)
        for part in (before, after):
            if part and part != full:
                owners.setdefault(part, set()).add(full)
    return {part: next(iter(fulls)) for part, fulls in owners.items() if len(fulls) == 1}


def titles_match(entry_title: str, book_title: str, book_subtitle: str = "", unique: dict[str, str] | None = None) -> bool:
    """True when entry_title names the same book as book_title (and optional subtitle).

    Full titles are compared first (ignoring case and punctuation, and treating "Title: Subtitle"
    as the same as a title-plus-subtitle pair). A colon-split part is only used when it is unique
    among the candidate titles (`unique`). A shared subtitle is never a matching key.
    """
    book_forms = _title_forms(book_title, book_subtitle)
    if _norm(entry_title) in book_forms:
        return True
    if not unique:
        return False
    entry_full = _norm(entry_title)
    for part in _colon_parts(entry_title):
        if part and part in unique and (part in book_forms or unique[part] in book_forms):
            return True
    book_label = f"{book_title}: {book_subtitle}" if book_subtitle else book_title
    for part in _colon_parts(book_label):
        if part and part in unique and (part == entry_full or unique[part] == entry_full):
            return True
    return False


def _title_keys(title: str) -> set[str]:
    """Normalised full title only. Kept for callers that still import this name."""
    return _title_forms(title)


def also_by_entries(book: Book, raw=None) -> list[dict]:
    """The Also By list with the current book left out.

    An entry is the current book when the full titles match (case and punctuation ignored, including
    "title subtitle" and "title: subtitle"). A colon-split part is used only when that part is unique
    among the Also By titles, so a shared subtitle never drops sibling books. `raw` overrides the
    configured list (master inheritance).
    """
    entries = normalize_also_by(raw if raw is not None else book.spec("also_by"))
    labels = [e["title"] for e in entries] + [book.title]
    if book.subtitle:
        labels.append(f"{book.title}: {book.subtitle}")
    unique = unique_colon_parts(labels)
    return [e for e in entries if not titles_match(e["title"], book.title, book.subtitle, unique)]


def _also_by_html(others: list[dict], store: str = "kdp") -> str:
    """`url_<store>` (url_apple, url_kobo...) on an entry wins over `url` for that store preset."""
    def item(e):
        t = f"<em>{esc(e['title'])}</em>"
        url = e.get(f"url_{store}") or e.get("url")
        if url:
            t = f'<a href="{esc(url)}">{t}</a>'
        if e.get("description"):
            t += f"<br/>{_inline(e['description'])}"
        return f"<li>{t}</li>"

    if not any(e.get("series") for e in others):
        return f'<ul class="plain">{"".join(item(e) for e in others)}</ul>'
    groups: dict[str, list[dict]] = {}
    for e in others:
        groups.setdefault(e.get("series", ""), []).append(e)

    def num(e):
        try:
            return (0, float(e["number"]))
        except (KeyError, ValueError):
            return (1, 0.0)
    out = ""
    for name, items in groups.items():
        if any("number" in e for e in items):
            items = sorted(items, key=num)  # stable: unnumbered keep their order, after the numbered
        out += f'<h2 class="series">{esc(name or "Other books")}</h2><ul class="plain">{"".join(item(e) for e in items)}</ul>'
    return out


class Builder:
    def __init__(self, book: Book, edition: str = "reader", arc: dict | None = None):
        if edition not in ("reader", "author"):
            raise ConfigError("edition must be 'reader' or 'author'")
        self.book, self.edition, self.arc = book, edition, arc
        from .images import settings
        self.assets = Assets(settings(book), book.data.get("image_alts"))
        self.cover_bytes, self.cover_ext = None, ""
        if book.cover:
            from .images import prepare_cover
            self.cover_bytes, self.cover_ext = prepare_cover(book.cover, settings(book)["optimize"])
        self.warnings: list[str] = []
        from .typography import resolve as resolve_typography
        self.typo = resolve_typography(book)
        if self.typo:
            self.warnings.extend(self.typo.warnings)

    def _scene_break(self) -> str:
        return self.typo.scene_break if self.typo else self.book.scene_break

    # ---- content lookup ------------------------------------------------
    def _text(self, sid: str, spec: dict) -> Chapter | None:
        """Chapter-like content for a text section: file, inline text, or loose file in front/back/."""
        b = self.book
        if spec.get("file"):
            path = b.base / spec["file"]
            if not path.is_file():
                raise ConfigError(f"{sid}: file not found: {path}")
            return load_chapter(path, self._scene_break())
        if str(spec.get("text") or "").strip():
            return Chapter("", md_block(str(spec["text"]).strip(), self._scene_break()), "", None, False)
        if spec.get("page"):  # a reusable page from the master folder, referenced by name
            from .master import find_page, pages_dir
            f = find_page(b.master_dir, str(spec["page"]))
            if not f:
                where = pages_dir(b.master_dir) if b.master_dir else "no master folder found (set master: in book.yaml)"
                raise ConfigError(f"{sid}: master page '{spec['page']}' not found in {where}")
            return load_chapter(f, self._scene_break())
        for d in b.matter_dirs:
            if d.is_dir() and (f := find_one(d, sid.replace("_", "-")) or find_one(d, sid)):
                return load_chapter(f, self._scene_break())
        if b.master_dir:  # fall back to a master page named after the section (about_author -> about-the-author.md)
            from .master import find_page
            for name in (sid, *PAGE_ALIASES.get(sid, ())):
                if f := find_page(b.master_dir, name):
                    return load_chapter(f, self._scene_break())
        return None

    def _imgs(self, body: str, base_dir: Path) -> str:
        return self.assets.rewrite(body, base_dir)

    # ---- section builders: each returns a list of Page ----------------
    def build_section(self, sid: str, spec: dict) -> list[Page]:
        b = self.book
        title_override = spec.get("title")
        if sid == "cover":
            if not b.cover:
                return []
            return [Page("cover", "cover.xhtml", "Cover",
                         f'<div class="cover"><img src="cover{self.cover_ext}" '
                         f'alt="{esc(b.title)} by {esc(b.author)}"/></div>', False)]
        if sid == "title_page":
            sub = f'<p class="subtitle">{esc(b.subtitle)}</p>' if b.subtitle else ""
            ed = '<p class="edition">Author Edition</p>' if self.edition == "author" else ""
            return [Page("title", "title.xhtml", "Title Page",
                         f'<section epub:type="titlepage" class="title-page"><h1 class="book-title">{esc(b.title)}</h1>'
                         f'{sub}<p class="author">{esc(b.author)}</p>{ed}</section>', False)]
        if sid == "copyright":
            cr = spec
            year = str(cr.get("year") or datetime.date.today().year)
            from .profile import LICENSES
            lic = str(cr.get("license") or "all-rights-reserved")
            if lic != "custom" and lic not in LICENSES:
                raise ConfigError(f"copyright.license must be one of {', '.join(LICENSES)} or custom")
            # license_text overrides the standard wording for any license type
            lic_line = str(cr.get("license_text") or "").strip() or (LICENSES[lic][1] if lic in LICENSES else "")
            holder = str(cr.get("holder") or b.author)
            lines = [] if _has_copyright_line(lic_line) else [f"Copyright &#169; {esc(year)} {esc(holder)}."]
            if lic_line:
                lines.append(esc(lic_line))
            lines += [_inline(str(x)) for x in cr.get("lines") or []]
            if cr.get("text"):
                lines.append(_inline(str(cr["text"])))
            if self.edition == "author":
                lines.append("Author edition. Contains working notes. Not for sale or distribution.")
            who = esc(b.title + (f": {b.subtitle}" if b.subtitle else ""))
            head = (f'<h1 class="copyright-title">Copyright</h1><p class="cr-book"><em>{who}</em></p>'
                    f'<p class="cr-author">by {esc(b.author)}</p>')
            if cr.get("file"):      # the author's own copyright wording (edited in the toolkit); the heading stays automatic
                fch = self._text("copyright", spec)
                body = self._imgs(fch.body, b.base) if fch is not None else ""
                extra = "<p>Author edition. Contains working notes. Not for sale or distribution.</p>" if self.edition == "author" else ""
                return [Page("copyright", "copyright.xhtml", "Copyright",
                             '<section epub:type="copyright-page" class="copyright">' + head + body + extra + "</section>", False)]
            return [Page("copyright", "copyright.xhtml", "Copyright",
                         '<section epub:type="copyright-page" class="copyright">' + head
                         + "".join(f"<p>{x}</p>" for x in lines) + "</section>", False)]
        if sid == "praise":
            from .cover import quotes_of
            qs = quotes_of(b)
            if not qs:
                return []
            inner = "".join(f"<blockquote><p>&#8220;{esc(q['text'])}&#8221;</p><p class=\"attr\">&#8212; "
                            f"{esc(' '.join(x for x in (q.get('attribution'), q.get('source')) if x))}</p></blockquote>" for q in qs)
            t = title_override or f"Praise for {b.title}"
            return [Page("praise", "praise.xhtml", t, f'<section epub:type="frontmatter" class="center"><h1>{esc(t)}</h1>{inner}</section>', False)]
        if sid == "ai_disclosure":
            from .aidisclosure import page_html
            cfgd = {k: v for k, v in (b.data.get("ai_disclosure") or {}).items() if k not in ("enabled", "title")}
            if not cfgd:
                return []
            t = title_override or (b.data.get("ai_disclosure") or {}).get("title") or "AI Usage"
            return [Page("ai_disclosure", "ai_disclosure.xhtml", t, page_html(cfgd, t), False)]
        if sid == "contents":
            return [Page("contents", "contents.xhtml", "Contents", "", False)]  # filled in later
        if sid == "epigraph" and isinstance(b.data.get("epigraph"), dict) and b.data["epigraph"].get("quote") and not spec.get("file"):
            e = b.data["epigraph"]
            attr = f'<p class="attr">{_inline(str(e["attribution"]))}</p>' if e.get("attribution") else ""
            return [Page("epigraph", "epigraph.xhtml", "Epigraph",
                         f'<section epub:type="epigraph" class="epigraph">{md_block(str(e["quote"]))}{attr}</section>',
                         False)]
        if sid in TEXT_SECTIONS:
            dtitle, etype, in_toc, heading = TEXT_SECTIONS[sid]
            ch = self._text(sid, spec)
            if ch is None:
                return []
            title = title_override or (ch.title if ch.explicit_title else "") or dtitle
            if sid == "sneak_peek" and not title_override and not ch.explicit_title and spec.get("next_title"):
                title = f"Sneak Peek: {spec['next_title']}"
            body = self._imgs(ch.body, ch.source.parent if ch.source else b.base)
            cls = {"dedication": "dedication", "epigraph": "epigraph"}.get(sid, "back")
            h = f"<h1>{esc(title)}</h1>" if heading else ""
            return [Page(sid, f"{sid}.xhtml", title, f'<section epub:type="{etype}" class="{cls}">{h}{body}</section>',
                         in_toc)]
        if sid == "maps":
            return self._maps(spec)
        if sid == "chapters":
            return self._chapters(spec)
        if sid == "dramatis_personae":
            return self._cast(spec, title_override or "Dramatis Personae", "dramatis")
        if sid == "glossary":
            return self._glossary(spec, title_override or "Glossary")
        if sid == "also_by":
            others = also_by_entries(b)
            if not others:
                return []
            li = _also_by_html(others, b.store)
            t = title_override or f"Also by {b.author}"
            return [Page("alsoby", "alsoby.xhtml", t, self._back(t, li))]
        if sid == "author_links":
            from .profile import dedupe_links
            items = [(str(i.get("label") or i["url"]), str(i["url"])) for i in spec.get("items", [])
                     if isinstance(i, dict) and i.get("url")]
            if b.data.get("newsletter_url"):
                items.append((str(b.data.get("newsletter_label") or "Join the newsletter"), str(b.data["newsletter_url"])))
            items = dedupe_links(items)
            if b.store != "kdp":  # another store's page (an Amazon author page in an Apple build) gets the book rejected
                from .stores import is_own, link_store, label
                dropped = [l for l, u in items if link_store(u) and not is_own(b.store, u)]
                if dropped and not any(f"author link(s) left out" in w for w in self.warnings):
                    self.warnings.append(f"store {b.store}: author link(s) left out because they point to another store: "
                                         + ", ".join(dropped) + f" ({label(b.store)} rejects links to other stores)")
                items = [(l, u) for l, u in items if not (link_store(u) and not is_own(b.store, u))]
            if not items:
                return []
            li = "".join(f'<li><a href="{esc(u)}">{esc(l)}</a></li>' for l, u in items)
            t = title_override or f"Follow {b.author}"
            return [Page("links", "links.xhtml", t, self._back(t, f'<ul class="plain">{li}</ul>'))]
        if sid in REFERENCE:
            return self._reference(sid, spec, title_override or REFERENCE[sid])
        raise ConfigError(f"unknown section id: {sid}")

    @staticmethod
    def _back(title: str, inner: str, etype: str = "backmatter", cls: str = "back") -> str:
        return f'<section epub:type="{etype}" class="{cls}"><h1>{esc(title)}</h1>{inner}</section>'

    def _cast(self, spec, title, fid) -> list[Page]:
        items = []
        for it in ([] if spec.get("file") else spec.get("items", [])):
            if isinstance(it, str):
                items.append((it, ""))
            elif isinstance(it, dict) and it.get("name"):
                items.append((str(it["name"]), str(it.get("description") or "")))
            else:
                raise ConfigError("each dramatis_personae entry needs a 'name'")
        if not items:
            ch = self._text("dramatis_personae", spec)
            if ch is None:
                return []
            return [Page(fid, f"{fid}.xhtml", title, self._back(title, self._imgs(ch.body, self.book.base)))]
        dl = "".join(f"<dt>{esc(n)}</dt><dd>{_inline(d)}</dd>" for n, d in items)
        return [Page(fid, f"{fid}.xhtml", title, self._back(title, f'<dl class="cast">{dl}</dl>'))]

    def _glossary(self, spec, title) -> list[Page]:
        items = [(str(i["term"]), str(i.get("definition", ""))) for i in ([] if spec.get("file") else spec.get("items", []))
                 if isinstance(i, dict) and i.get("term")]
        if items:
            dl = "".join(f"<dt>{esc(t)}</dt><dd>{_inline(d)}</dd>" for t, d in items)
            inner = f'<dl class="gloss">{dl}</dl>'
        else:
            ch = self._text("glossary", spec)
            if ch is None:
                return []
            inner = ch.body
        return [Page("glossary", "glossary.xhtml", title, self._back(title, inner, "glossary"))]

    def _maps(self, spec) -> list[Page]:
        figs = ""
        for it in spec.get("items", []):
            it = {"image": it} if isinstance(it, str) else it
            href = self.assets.add(self.book.base / it["image"])
            alt = esc(str(it.get("alt") or it.get("caption") or "Map"))
            cap = f'<p class="cap">{esc(str(it["caption"]))}</p>' if it.get("caption") else ""
            figs += f'<div class="fig"><img src="{href}" alt="{alt}"/>{cap}</div>'
        if not figs:
            return []
        t = spec.get("title") or "Maps"
        return [Page("maps", "maps.xhtml", t, f'<section epub:type="frontmatter"><h1>{esc(t)}</h1>{figs}</section>')]

    def _chapters(self, spec) -> list[Page]:
        b = self.book
        chapters = load_chapters(b.chapters_dir, self._scene_break(), b.interludes_enabled(), self.warnings)
        from .statbox import undefined_styles
        for i, c in enumerate(chapters, 1):
            for name in undefined_styles(c.body, b.box_styles):
                self.warnings.append(f"chapter {i} uses style={name} but no look called {name!r} is saved under litrpg: styles: in book.yaml; "
                                     "the default look is used")
        parts = b.data.get("parts") or []
        parts_on = (b.data.get("sections") or {}).get("part_dividers", True)
        parts_on = parts_on.get("enabled", True) if isinstance(parts_on, dict) else parts_on
        before: dict[int, dict] = {}
        for p in parts if parts_on else []:
            if not isinstance(p, dict) or not p.get("title"):
                raise ConfigError("each parts entry needs a 'title' and 'before'")
            idx = p.get("before")
            if isinstance(idx, str):
                idx = next((i for i, c in enumerate(chapters, 1) if c.source and c.source.stem == idx), None)
            if not isinstance(idx, int) or not 1 <= idx <= len(chapters):
                raise ConfigError(f"parts: 'before' must be a chapter number 1-{len(chapters)} or a file stem")
            before[idx] = p
        pages = []
        for i, ch in enumerate(chapters, 1):
            if i in before:
                p = before[i]
                sub = md_block(str(p["subtitle"])) if p.get("subtitle") else ""
                pages.append(Page(f"part{i:03d}", f"part{i:03d}.xhtml", str(p["title"]),
                                  f'<section epub:type="part" class="part"><h1>{esc(str(p["title"]))}</h1>{sub}</section>'))
            etype = "chapter"
            body = self._imgs(ch.body, ch.source.parent)
            if self.typo:
                from .typography import chapter_heading, mark_first_paragraph
                head = chapter_heading(ch.title, i, self.typo)
                body = mark_first_paragraph(body)
                section = f'<section epub:type="{etype}" class="chapter">{head}{body}</section>'
            else:
                section = f'<section epub:type="{etype}" class="chapter"><h1>{esc(ch.title)}</h1>{body}</section>'
            pages.append(Page(f"ch{i:03d}", f"ch{i:03d}.xhtml", ch.title, section))
        return pages

    def _reference(self, sid: str, spec: dict, title: str) -> list[Page]:
        """reference/<sid>.md|txt|docx, or a reference/<sid>/ folder (one page per file)."""
        b = self.book
        d = b.reference_dir
        single = spec.get("file") and b.base / spec["file"] or (find_one(d, sid.replace("_", "-")) or find_one(d, sid) if d.is_dir() else None)
        folder = next((d / n for n in (sid, sid.replace("_", "-")) if (d / n).is_dir()), None) if d.is_dir() else None
        wrap = lambda t, inner: f'<section epub:type="appendix" class="back ref"><h1>{esc(t)}</h1>{inner}</section>'  # noqa: E731
        if single:
            ch = load_chapter(Path(single), self._scene_break())
            t = spec.get("title") or (ch.title if ch.explicit_title else title)
            return [Page(sid, f"ref_{sid}.xhtml", t, wrap(t, self._imgs(ch.body, Path(single).parent)))]
        if folder:
            files = find_files(folder)
            pages = [Page(sid, f"ref_{sid}.xhtml", title, wrap(title, "<p>" + esc(f"{len(files)} documents follow.") + "</p>"))]
            for i, f in enumerate(files, 1):
                ch = load_chapter(f, self._scene_break())
                pages.append(Page(f"{sid}{i:02d}", f"ref_{sid}_{i:02d}.xhtml", ch.title,
                                  wrap(ch.title, self._imgs(ch.body, f.parent))))
            return pages if files else []
        return []

    # ---- orchestration --------------------------------------------------
    def enabled(self, sid: str, pages_exist: bool) -> bool:
        sec = (self.book.data.get("sections") or {}).get(sid)
        explicit = sec if isinstance(sec, bool) else (sec.get("enabled") if isinstance(sec, dict) else None)
        if explicit is None:
            explicit = self.book.spec(sid).get("enabled")
        if explicit is False:
            return False
        if explicit is True:
            if not pages_exist:
                self.warnings.append(f"section '{sid}' is enabled but has no content; skipped")
            return pages_exist
        if sid in REFERENCE and self.edition != "author":
            return False
        if sid in ("praise", "ai_disclosure"):
            return False  # only when switched on explicitly
        return pages_exist

    def order(self) -> list[str]:
        custom = self.book.data.get("order")
        if not custom:
            return list(DEFAULT_ORDER)
        bad = [s for s in custom if s not in DEFAULT_ORDER]
        if bad:
            raise ConfigError(f"unknown section id(s) in 'order': {', '.join(bad)}. Valid: {', '.join(DEFAULT_ORDER)}")
        if "chapters" not in custom:
            raise ConfigError("'order' must include 'chapters'")
        order = list(custom)
        order += [s for s in REFERENCE if s not in order]  # reference sections never get lost
        return order

    def pages(self) -> list[Page]:
        P: list[Page] = []
        order = self.order()
        for sid in order:
            built = self.build_section(sid, self.book.spec(sid))
            if self.enabled(sid, bool(built)):
                P += built
        if self.book.data.get("order"):
            for sid in DEFAULT_ORDER:
                if sid not in order and self.enabled(sid, bool(self.build_section(sid, self.book.spec(sid)))):
                    self.warnings.append(f"section '{sid}' has content but is not in 'order'; skipped")
        if not any(p.id == "contents" for p in P):
            from .stores import label
            who = "KDP" if self.book.store == "kdp" else label(self.book.store)
            self.warnings.append(f"Contents page is disabled: {who} expects a linked table of contents")
        if not any(p.id == "copyright" for p in P):
            self.warnings.append("Copyright page is disabled")
        if self.arc is not None:  # Advance Reader Copy: notice first (after the cover), optional watermark per chapter
            from .arc import notice_body, watermark_chapter
            at = 1 if P and P[0].id == "cover" else 0
            P.insert(at, Page("arc", "arc.xhtml", "Advance Reader Copy", notice_body(self.book, self.arc), False))
            if self.arc["watermark"]:
                for p in P:
                    if p.id.startswith("ch") and p.id[2:].isdigit():
                        p.body = watermark_chapter(p.body, self.arc)
        toc = "".join(f'<li><a href="{p.fn}">{esc(p.title)}</a></li>' for p in P if p.in_toc)
        for p in P:
            if p.id == "contents":
                p.body = f'<section class="toc"><h1>Contents</h1><ol>{toc}</ol></section>'
        return P


def _listed(P: list[Page]) -> list[Page]:
    return [p for p in P if p.id == "contents" or p.in_toc]


def _nav(book: Book, P: list[Page]) -> str:
    li = "".join(f'<li><a href="{p.fn}">{esc(p.title)}</a></li>' for p in _listed(P))
    lm = ""
    if any(p.id == "cover" for p in P):
        lm += '<li><a epub:type="cover" href="cover.xhtml">Cover</a></li>'
    if any(p.id == "contents" for p in P):
        lm += '<li><a epub:type="toc" href="contents.xhtml">Contents</a></li>'
    first = next(p for p in P if p.id.startswith("ch"))
    lm += f'<li><a epub:type="bodymatter" href="{first.fn}">Begin Reading</a></li>'
    return _page("Navigation", f'<nav epub:type="toc" id="toc"><h1>Contents</h1><ol>{li}</ol></nav>'
                 f'<nav epub:type="landmarks" id="landmarks" hidden="hidden"><ol>{lm}</ol></nav>', book.language)


def _ncx(book: Book, identifier: str, P: list[Page]) -> str:
    nav = "".join(f'<navPoint id="np{i}" playOrder="{i}"><navLabel><text>{esc(p.title)}</text></navLabel>'
                  f'<content src="{p.fn}"/></navPoint>' for i, p in enumerate(_listed(P), 1))
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
            f'<head><meta name="dtb:uid" content="{esc(identifier)}"/><meta name="dtb:depth" content="1"/>'
            '<meta name="dtb:totalPageCount" content="0"/><meta name="dtb:maxPageNumber" content="0"/></head>'
            f'<docTitle><text>{esc(book.title)}</text></docTitle>'
            f'<docAuthor><text>{esc(book.author)}</text></docAuthor><navMap>{nav}</navMap></ncx>\n')


def _opf(book: Book, identifier: str, P: list[Page], assets: Assets, version: str = "", cover_ext: str = "",
         fonts: list[tuple[str, str, str]] | None = None) -> str:
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    md = [f'<dc:identifier id="uid">{esc(identifier)}</dc:identifier>', f'<dc:title id="t-main">{esc(book.title)}</dc:title>',
          '<meta refines="#t-main" property="title-type">main</meta><meta refines="#t-main" property="display-seq">1</meta>']
    if book.subtitle:
        md += [f'<dc:title id="t-sub">{esc(book.subtitle)}</dc:title>',
               '<meta refines="#t-sub" property="title-type">subtitle</meta><meta refines="#t-sub" property="display-seq">2</meta>']
    md += [f"<dc:creator>{esc(book.author)}</dc:creator>", f"<dc:language>{esc(book.language)}</dc:language>"]
    if book.publisher:
        md.append(f"<dc:publisher>{esc(book.publisher)}</dc:publisher>")
    if book.description:
        md.append(f"<dc:description>{esc(book.description)}</dc:description>")
    md += [f"<dc:subject>{esc(s)}</dc:subject>" for s in book.subjects]
    md.append(f'<meta property="dcterms:modified">{now}</meta>')
    from .accessibility import opf_meta
    md += opf_meta(book, P, any(p.id == "contents" for p in P))
    if version:
        md.append(f'<meta name="seriousbooks-toolkit:version" content="{esc(version)}"/>')
    md.append(f'<meta name="seriousbooks-toolkit:store" content="{esc(book.store)}"/>')
    prefix = ""
    if book.store == "apple" and fonts:  # Apple Books ignores embedded fonts unless this is set
        md.append('<meta property="ibooks:specified-fonts">true</meta>')
        prefix = ' prefix="ibooks: http://vocabulary.itunes.apple.com/rdf/ibooks/vocabulary-extensions-1.0/"'
    man = ['<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
           '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
           '<item id="css" href="style.css" media-type="text/css"/>']
    if book.cover and any(p.id == "cover" for p in P):
        ext = cover_ext
        md.append('<meta name="cover" content="cover-img"/>')
        man.append(f'<item id="cover-img" href="cover{ext}" media-type="{MEDIA[ext]}" properties="cover-image"/>')
    man += [f'<item id="img{i}" href="{href}" media-type="{MEDIA[Path(href).suffix]}"/>'
            for i, href in enumerate(assets.files.values(), 1)]
    if fonts:
        man += [f'<item id="font{i}" href="{href}" media-type="{mt}"/>'
                for i, (href, _data, mt) in enumerate(fonts, 1)]
    man += [f'<item id="{p.id}" href="{p.fn}" media-type="application/xhtml+xml"/>' for p in P]
    spine = "".join(f'<itemref idref="{p.id}"/>' for p in P)
    guide = ("<guide>" + ('<reference type="cover" title="Cover" href="cover.xhtml"/>' if any(p.id == "cover" for p in P) else "")
             + ('<reference type="toc" title="Contents" href="contents.xhtml"/>' if any(p.id == "contents" for p in P) else "")
             + "</guide>")
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            f'<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid" xml:lang="{esc(book.language)}"{prefix}>'
            f'<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">{"".join(md)}</metadata>'
            f'<manifest>{"".join(man)}</manifest><spine toc="ncx">{spine}</spine>{guide}</package>\n')


def default_output(book: Book, edition: str = "reader", version: str = "", arc: dict | None = None) -> Path:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", book.title).strip("-") or "book"
    name = slug + (f"_v{version}" if version else "") + ("_author" if edition == "author" else "")
    if arc is not None:
        from .arc import slug as rslug
        name += "_ARC" + (f"_{rslug(arc['reviewer'])}" if arc.get("reviewer") else "")
    name += f"_{book.store}" if getattr(book, "store", "kdp") != "kdp" else ""
    return book.base / "output" / f"{name}.epub"


def build_epub(book: Book, output: str | Path | None = None, edition: str = "reader",
               version: str = "", arc: dict | None = None) -> BuildResult:
    """`arc` (from arc.settings) makes an Advance Reader Copy: notice page, optional watermark, own identifier."""
    bld = Builder(book, edition, arc)
    P = bld.pages()
    if not any(p.id.startswith("ch") for p in P):
        raise ConfigError("no chapters found")
    from .accessibility import missing_alt, settings as a11y_settings
    gaps = missing_alt(P)
    if gaps:
        names = {href: path.name for path, href in bld.assets.files.items()}
        where = "; ".join(f"{names.get(src, src.split('/')[-1])} in {title}" for title, src in gaps[:5]) + (" ..." if len(gaps) > 5 else "")
        msg = (f"accessibility: {len(gaps)} image(s) have no alt text ({where}). Describe each one: "
               "![a short description](../images/x.jpg) in Markdown, or image_alts: in book.yaml")
        if a11y_settings(book).get("require_alt"):
            raise ConfigError(msg + " (accessibility.require_alt is on)")
        bld.warnings.append(msg)
    identifier = book.identifier
    if edition == "author":  # a separate edition needs its own id
        import uuid
        identifier = ("urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, identifier + ":author-edition"))
                      if identifier.startswith("urn:uuid:") else identifier + "-author-edition")
    if arc is not None:
        from .arc import identifier as arc_id
        identifier = arc_id(identifier, arc.get("reviewer", ""))
    out = Path(output) if output else (book.output if book.output and edition == "reader" and arc is None
                                       else default_output(book, edition, version, arc))
    out.parent.mkdir(parents=True, exist_ok=True)
    css = resources.files("seriousbooks_toolkit").joinpath("style.css").read_text(encoding="utf-8")
    extra = book.data.get("extra_css")
    if extra:
        css += "\n" + (book.base / str(extra)).read_text(encoding="utf-8")
    fonts = []
    from .statbox import box_css
    css += "\n" + box_css(book.box_style, book.box_styles)
    from .storyblocks import story_css
    css += "\n" + story_css("double", book.box_styles)
    if bld.typo:
        from .typography import epub_css, font_files
        css += "\n" + epub_css(bld.typo)
        fonts = font_files(bld.typo)

    def put(z, name, data, stored=False):
        zi = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))  # reproducible timestamps
        zi.compress_type = zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED
        zi.external_attr = 0o644 << 16
        z.writestr(zi, data)

    with zipfile.ZipFile(out, "w") as z:
        put(z, "mimetype", "application/epub+zip", stored=True)
        put(z, "META-INF/container.xml",
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
            '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
            '</rootfiles></container>\n')
        put(z, "OEBPS/content.opf", _opf(book, identifier, P, bld.assets, version, bld.cover_ext, fonts))
        put(z, "OEBPS/toc.ncx", _ncx(book, identifier, P))
        put(z, "OEBPS/nav.xhtml", _nav(book, P))
        put(z, "OEBPS/style.css", css)
        for href, data, _mt in fonts:
            put(z, f"OEBPS/{href}", data)
        if book.cover and any(p.id == "cover" for p in P):
            put(z, f"OEBPS/cover{bld.cover_ext}", bld.cover_bytes)
        for path, href in bld.assets.files.items():
            put(z, f"OEBPS/{href}", bld.assets.data(path))
        for p in P:
            put(z, f"OEBPS/{p.fn}", _page(p.title, xml_safe(p.body), book.language))
    return BuildResult(out, bld.warnings, P)


def section_presence(book, edition: str = "reader") -> dict:
    """For each front/back matter section: whether it has content, and whether auto would include it."""
    b = Builder(book, edition)
    skip = {"chapters", "cover"}
    out = {}
    for sid in DEFAULT_ORDER:
        if sid in skip:
            continue
        has = bool(b.build_section(sid, book.spec(sid)))
        if sid in REFERENCE and edition != "author":
            auto = False
        elif sid in ("praise", "ai_disclosure"):
            auto = False
        else:
            auto = has
        out[sid] = {"has_content": has, "included_if_auto": auto}
    return out
