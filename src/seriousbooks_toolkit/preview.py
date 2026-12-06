"""In-app EPUB preview: read a built book offline, in reading order.

Unzips nothing to disk. The OPF spine is the page order; the EPUB3 nav is the Contents
list. Requested zip paths are sanitised (no zip-slip). Documents are rewritten so
styles, images and internal links go through the token-protected preview endpoints,
scripts are stripped, and preview-only theme/font-size CSS can be injected.
"""
from __future__ import annotations

import posixpath
import re
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from .config import Book, ConfigError
from .convert import chapter_files

# Namespaced EPUB tags appear as {uri}local when parsed without prefixes.
_NAV_TYPE = "toc"


def latest_epub(book: Book) -> Path | None:
    """The newest .epub in output/, or None."""
    folder = book.base / "output"
    if not folder.is_dir():
        return None
    epubs = sorted(folder.glob("*.epub"), key=lambda p: p.stat().st_mtime)
    return epubs[-1] if epubs else None


def is_stale(book: Book, epub: Path) -> bool:
    if not book.chapters_dir.is_dir():
        return False
    files, _ = chapter_files(book.chapters_dir, book.interludes_enabled())
    built = epub.stat().st_mtime
    return any(f.stat().st_mtime > built for f in files)


def zip_members(z: ZipFile) -> dict[str, str]:
    """Normalised zip path -> actual ZipInfo name. Entries that would zip-slip are dropped."""
    out: dict[str, str] = {}
    for name in z.namelist():
        if name.endswith("/"):
            continue
        norm = _normalise_member(name)
        if norm:
            out[norm] = name
    return out


def _normalise_member(name: str) -> str | None:
    raw = str(name).replace("\\", "/").split("?")[0].split("#")[0].strip()
    if not raw or raw.startswith("/") or ":" in raw.split("/")[0]:
        return None
    # Reject any path segment that is ".." so a name like "OEBPS/foo/../../etc/passwd" is out.
    parts = [p for p in raw.split("/") if p and p != "."]
    if any(p == ".." or p == "" for p in parts):
        return None
    norm = posixpath.normpath("/".join(parts))
    if norm in (".", "..") or norm.startswith("../") or norm.startswith("/"):
        return None
    return norm


def resolve_member(base: str, href: str, members: dict[str, str]) -> str | None:
    """Resolve a relative href against a zip directory (the OPF folder or a document folder)."""
    if href is None:
        return None
    href = str(href).strip()
    if not href or href.startswith(("#", "mailto:", "data:", "javascript:", "http://", "https://", "//")):
        return None
    href = href.split("#")[0].split("?")[0]
    if not href:
        return None
    href = href.replace("\\", "/")
    if href.startswith("/"):
        href = href.lstrip("/")
        base = ""
    if ":" in href.split("/")[0]:
        return None
    # A full zip path (what the GUI sends back) already names a member.
    direct = _normalise_member(href)
    if direct and direct in members:
        return direct
    joined = posixpath.join(base, href) if base else href
    norm = _normalise_member(joined)
    if not norm or norm not in members:
        return None
    return norm


def _opf(z: ZipFile, members: dict[str, str]):
    if "META-INF/container.xml" not in members:
        raise ConfigError("this EPUB has no META-INF/container.xml")
    try:
        cont = ET.fromstring(z.read(members["META-INF/container.xml"]))
    except ET.ParseError as e:
        raise ConfigError(f"cannot read container.xml: {e}") from e
    rootfile = cont.find(".//{*}rootfile")
    if rootfile is None or not rootfile.get("full-path"):
        raise ConfigError("container.xml has no rootfile")
    opf_path = _normalise_member(rootfile.get("full-path"))
    if not opf_path or opf_path not in members:
        raise ConfigError("package document path is missing or unsafe")
    try:
        root = ET.fromstring(z.read(members[opf_path]))
    except ET.ParseError as e:
        raise ConfigError(f"cannot read the package document: {e}") from e
    return opf_path, posixpath.dirname(opf_path), root



def _parse_nav_html(raw: str, nav_member: str, members: dict[str, str]) -> list[dict]:
    """Regex fallback when the nav document is not strict XML."""
    base = posixpath.dirname(nav_member)
    toc = re.search(r'<nav\b[^>]*(?:epub:type|type)\s*=\s*["\']toc["\'][^>]*>(.*?)</nav>', raw, re.I | re.S)
    chunk = toc.group(1) if toc else raw
    out = []
    for m in re.finditer(r'<a\b[^>]*href\s*=\s*["\']([^"\']+)["\'][^>]*>(.*?)</a>', chunk, re.I | re.S):
        href = resolve_member(base, m.group(1), members)
        title = re.sub(r"<[^>]+>", "", m.group(2))
        title = re.sub(r"\s+", " ", title).strip()
        if href:
            out.append({"href": href, "title": title or posixpath.basename(href), "level": 1})
    return out


def _text(el) -> str:
    return "".join(el.itertext()).strip() if el is not None else ""


def _parse_nav(z: ZipFile, members: dict[str, str], nav_member: str) -> list[dict]:
    """Flat Contents list from the EPUB3 nav document (nav epub:type=toc)."""
    raw = z.read(members[nav_member])
    try:
        tree = ET.fromstring(raw)
    except ET.ParseError:
        return _parse_nav_html(raw.decode("utf-8", "replace"), nav_member, members)
    nav_el = None
    for nav in tree.iter():
        if not nav.tag.endswith("}nav") and nav.tag != "nav":
            continue
        typ = (nav.get("{http://www.idpf.org/2007/ops}type") or nav.get("epub:type") or "")
        if typ == _NAV_TYPE or typ.split()[0:1] == [_NAV_TYPE] or "toc" in typ.split():
            nav_el = nav
            break
    if nav_el is None:
        # Fall back to the first nav, or any ol of links.
        nav_el = next((n for n in tree.iter() if (n.tag.endswith("}nav") or n.tag == "nav")), tree)
    out: list[dict] = []
    base = posixpath.dirname(nav_member)

    def walk(el, level: int):
        for child in list(el):
            tag = child.tag.split("}")[-1]
            if tag == "li":
                a = next((c for c in child if c.tag.split("}")[-1] == "a" and c.get("href")), None)
                if a is not None:
                    href = resolve_member(base, a.get("href"), members)
                    title = _text(a) or (posixpath.basename(href) if href else "")
                    if href:
                        out.append({"href": href, "title": title, "level": level})
                for c in child:
                    if c.tag.split("}")[-1] in ("ol", "ul"):
                        walk(c, level + 1)
            elif tag in ("ol", "ul", "nav"):
                walk(child, level)

    walk(nav_el, 1)
    return out


def _title_from_doc(z: ZipFile, members: dict[str, str], member: str) -> str:
    try:
        raw = z.read(members[member]).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return posixpath.basename(member)
    m = re.search(r"<title[^>]*>(.*?)</title>", raw, re.I | re.S)
    if m:
        title = re.sub(r"\s+", " ", m.group(1)).strip()
        if title:
            return title
    m = re.search(r"<h1[^>]*>(.*?)</h1>", raw, re.I | re.S)
    if m:
        title = re.sub(r"<[^>]+>", "", m.group(1))
        title = re.sub(r"\s+", " ", title).strip()
        if title:
            return title
    return posixpath.splitext(posixpath.basename(member))[0]


def parse_epub(path: str | Path) -> dict:
    """Spine, Contents nav, and metadata for a built EPUB. Raises ConfigError on a bad file."""
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"EPUB not found: {path}")
    try:
        z = ZipFile(path)
    except BadZipFile as e:
        raise ConfigError(f"cannot open EPUB: {e}") from e
    with z:
        members = zip_members(z)
        opf_path, opf_dir, root = _opf(z, members)
        items = {}
        for it in root.iter():
            if it.tag.endswith("}item") or it.tag == "item":
                iid = it.get("id")
                if iid:
                    items[iid] = it
        spine = []
        for ref in root.iter():
            if not (ref.tag.endswith("}itemref") or ref.tag == "itemref"):
                continue
            parent = None  # itemref only counts under spine: we accept all itemrefs in package order
        # Walk the spine element specifically
        spine_el = next((el for el in root.iter() if el.tag.endswith("}spine") or el.tag == "spine"), None)
        if spine_el is None:
            raise ConfigError("the EPUB has no spine")
        for ref in list(spine_el):
            if not (ref.tag.endswith("}itemref") or ref.tag == "itemref"):
                continue
            item = items.get(ref.get("idref") or "")
            if item is None:
                continue
            href = resolve_member(opf_dir, item.get("href") or "", members)
            if href:
                spine.append(href)
        nav_member = None
        for it in items.values():
            props = (it.get("properties") or "").split()
            if "nav" in props:
                nav_member = resolve_member(opf_dir, it.get("href") or "", members)
                if nav_member:
                    break
        nav = _parse_nav(z, members, nav_member) if nav_member else []
        titles = {n["href"]: n["title"] for n in nav}
        pages = []
        for href in spine:
            pages.append({"href": href, "title": titles.get(href) or _title_from_doc(z, members, href)})
        title = ""
        for el in root.iter():
            if el.tag.endswith("}title") or el.tag == "title":
                # dc:title, not an HTML title
                if "dc" in (el.tag or "") or el.tag.endswith("}title"):
                    # OPF dc:title is {http://purl.org/dc/elements/1.1/}title
                    if "purl.org/dc" in el.tag or el.tag == "title":
                        title = (el.text or "").strip()
                        if title:
                            break
        if not title:
            title = path.stem
        return {"path": str(path), "title": title, "spine": pages, "nav": nav,
                "opf": opf_path, "nav_href": nav_member}


def preview_state(book: Book) -> dict:
    """What the GUI Preview page needs: latest EPUB, stale flag, spine and Contents."""
    epub = latest_epub(book)
    out = {"title": book.title, "author": book.author, "epub": None, "rel": None,
           "stale": False, "built": None, "spine": [], "nav": [], "size_bytes": 0}
    if not epub:
        return out
    try:
        info = parse_epub(epub)
    except ConfigError as e:
        out["error"] = str(e)
        out["epub"] = epub.name
        out["rel"] = epub.resolve().relative_to(book.base.resolve()).as_posix()
        return out
    import datetime
    out.update({
        "epub": epub.name,
        "rel": epub.resolve().relative_to(book.base.resolve()).as_posix(),
        "stale": is_stale(book, epub),
        "built": datetime.datetime.fromtimestamp(epub.stat().st_mtime).astimezone().isoformat(timespec="seconds"),
        "size_bytes": epub.stat().st_size,
        "spine": info["spine"],
        "nav": info["nav"],
        "book_title": info["title"],
    })
    return out


def open_epub(path: str | Path) -> tuple[ZipFile, dict[str, str]]:
    path = Path(path)
    try:
        z = ZipFile(path)
    except BadZipFile as e:
        raise ConfigError(f"cannot open EPUB: {e}") from e
    return z, zip_members(z)


def safe_read(z: ZipFile, members: dict[str, str], href: str) -> tuple[str, bytes]:
    """Return (normalised member, bytes) or raise ConfigError. Never follows zip-slip paths."""
    norm = _normalise_member(href) if href else None
    if not norm or norm not in members:
        raise ConfigError("that file is not in this EPUB")
    return norm, z.read(members[norm])


_STRIP_TAGS = re.compile(
    r"<(script|iframe|object|embed|form|applet|video|audio|source|track)(\s[^>]*)?>.*?</\1\s*>"
    r"|<(script|iframe|object|embed|form|applet|meta|base)(\s[^>]*)?/>",
    re.I | re.S,
)
# Keep stylesheet <link rel="stylesheet"> — handled after a more careful pass.
_EVENT_ATTR = re.compile(r"\s+on[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", re.I)
_META_REFRESH = re.compile(r"<meta\b[^>]*http-equiv\s*=\s*[\"']?refresh[\"']?[^>]*>", re.I)
_ATTR = re.compile(r"\b(src|href|xlink:href)\s*=\s*([\"'])([^\"']+)\2", re.I)
_CSS_URL = re.compile(r"url\(\s*([\"']?)([^\"')]+)\1\s*\)", re.I)
_SAFE_LINK = re.compile(r"<link\b[^>]*>", re.I)


def _is_stylesheet_link(tag: str) -> bool:
    return bool(re.search(r"rel\s*=\s*[\"']?stylesheet", tag, re.I))


def rewrite_css(css: str, doc_dir: str, members: dict[str, str], asset_url) -> str:
    def repl(m):
        href = m.group(2).strip()
        if href.startswith(("data:", "http://", "https://", "#")):
            return m.group(0)
        resolved = resolve_member(doc_dir, href, members)
        if not resolved:
            return "url()"  # drop unsafe or missing
        return f'url("{asset_url(resolved)}")'
    return _CSS_URL.sub(repl, css)


THEMES = {
    "white": {"bg": "#ffffff", "fg": "#161513", "muted": "#3f3b35"},
    "sepia": {"bg": "#f4ecd8", "fg": "#5b4636", "muted": "#7a6552"},
    "dark": {"bg": "#12110f", "fg": "#e8e4dc", "muted": "#b7b1a6"},
}


def theme_css(theme: str = "white", size: int = 18) -> str:
    if theme not in THEMES:
        theme = "white"
    try:
        size = int(size)
    except (TypeError, ValueError):
        size = 18
    size = max(12, min(size, 32))
    t = THEMES[theme]
    return (
        f"/* preview-only; not part of the book */\n"
        f"html, body {{ height: 100%; background: {t['bg']}; color: {t['fg']}; }}\n"
        f"body {{ min-height: 100%; font-size: {size}px; line-height: 1.55; margin: 1.1em 1.25em 2em; }}\n"
        f"a {{ color: inherit; }}\n"
        f"img, svg {{ max-width: 100%; height: auto; }}\n"
        f".cover img {{ max-height: 90vh; }}\n"
    )


def rewrite_document(html: str, doc_member: str, members: dict[str, str], *,
                     asset_url, doc_hash_url, theme: str = "white", size: int = 18) -> str:
    """Strip active content and point resources at token-protected preview URLs."""
    doc_dir = posixpath.dirname(doc_member)
    # Drop dangerous tags, but keep stylesheet links (filtered below).
    def link_filter(m):
        tag = m.group(0)
        if _is_stylesheet_link(tag):
            return tag
        return ""
    html = _SAFE_LINK.sub(link_filter, html)
    html = _STRIP_TAGS.sub("", html)
    html = _META_REFRESH.sub("", html)
    html = _EVENT_ATTR.sub("", html)

    def attr_repl(m):
        attr, quote, href = m.group(1), m.group(2), m.group(3)
        low = href.strip()
        if low.startswith(("data:", "mailto:", "http://", "https://")):
            if low.lower().startswith("javascript:"):
                return f"{attr}={quote}#{quote}"
            return m.group(0)
        if low.startswith(("#",)):
            return m.group(0)
        if low.lower().startswith("javascript:"):
            return f"{attr}={quote}#{quote}"
        resolved = resolve_member(doc_dir, href, members)
        if not resolved:
            return f"{attr}={quote}#{quote}"
        if attr.lower() == "href" and resolved.lower().endswith((".xhtml", ".html", ".htm", ".xml")):
            return f'{attr}={quote}{doc_hash_url(resolved)}{quote} target={quote}_parent{quote}'
        return f"{attr}={quote}{asset_url(resolved)}{quote}"

    html = _ATTR.sub(attr_repl, html)
    inject = f"<style id=\"preview-theme\">{theme_css(theme, size)}</style>"
    if re.search(r"</head>", html, re.I):
        html = re.sub(r"</head>", inject + "</head>", html, count=1, flags=re.I)
    else:
        html = inject + html
    return html


def guess_type(name: str) -> str:
    ext = posixpath.splitext(name)[1].lower()
    return {
        ".css": "text/css; charset=utf-8",
        ".xhtml": "application/xhtml+xml; charset=utf-8",
        ".html": "text/html; charset=utf-8",
        ".htm": "text/html; charset=utf-8",
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
        ".gif": "image/gif", ".svg": "image/svg+xml", ".webp": "image/webp",
        ".ttf": "font/ttf", ".otf": "font/otf", ".woff": "font/woff", ".woff2": "font/woff2",
        ".ncx": "application/x-dtbncx+xml",
    }.get(ext, "application/octet-stream")
