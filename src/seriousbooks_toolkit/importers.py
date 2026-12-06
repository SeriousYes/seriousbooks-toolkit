"""Import a manuscript from Google Docs (an exported .docx, .html/.zip, .md or .txt) or a Scrivener
project (.scriv) into numbered Markdown chapter files. The source is only read, never changed.

Google Docs: File > Download > Microsoft Word (.docx), Web page (.html, zipped) or Markdown (.md).
The document is split into chapters at each Heading 1 (or Title). Plain text and RTF split at lines
that start with "Chapter", "Prologue", "Epilogue" or "Part".

Scrivener: the binder order in project.scrivx is kept. Each top-level item in the Draft (Manuscript)
folder becomes one chapter; a folder's text documents are joined with scene breaks. Documents marked
"Include in Compile: No" are skipped. RTF is turned into text with the pure-Python striprtf package.
"""
from __future__ import annotations

import html
import re
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET

from .config import ConfigError
from .convert import SCENE_BREAK, find_files

KINDS = ("scrivener", "docx", "html", "md", "txt", "rtf")
SPLIT_LINE = re.compile(r"^\s*(chapter\b|prologue\b|epilogue\b|part\s+[\divxlc]+\b|part\s+(one|two|three|four|five)\b)", re.I)
SHORT_OPENING = 40  # words; text before the first heading shorter than this is treated as a title page and skipped


def detect(source: Path) -> str:
    source = Path(source)
    if source.is_dir():
        if source.suffix.lower() == ".scriv" or list(source.glob("*.scrivx")):
            return "scrivener"
        raise ConfigError(f"{source} is a folder but not a Scrivener project (.scriv with a .scrivx file inside)")
    ext = source.suffix.lower()
    if ext == ".scrivx":
        return "scrivener"
    if ext in (".htm", ".html", ".zip"):
        return "html"
    if ext in (".md", ".markdown"):
        return "md"
    if ext in (".docx", ".txt", ".rtf"):
        return ext[1:]
    raise ConfigError(f"can't import {source.name}: use a Google Docs export (.docx, .html, .zip, .md, .txt, .rtf) "
                      "or a Scrivener project (.scriv)")


# ---- RTF ---------------------------------------------------------------------------------------
def rtf_text(rtf: str) -> str:
    from striprtf.striprtf import rtf_to_text
    return rtf_to_text(rtf, errors="ignore").replace("\r\n", "\n").replace("\r", "\n")


def _md_escape(line: str) -> str:
    """Keep imported prose from turning into Markdown lists/headings by accident."""
    if re.match(r"^\s*(#|>|[-+*]\s|\d+[.)]\s)", line) and not SCENE_BREAK.match(line):
        return "\\" + line.lstrip()
    return line


def text_to_md(text: str) -> str:
    """Plain text (one paragraph per line or per blank-line block) to Markdown paragraphs."""
    out = []
    for block in re.split(r"\n\s*\n|\n", text.strip()):
        b = " ".join(block.split())
        if not b:
            continue
        out.append("* * *" if SCENE_BREAK.match(b) else _md_escape(b))
    return "\n\n".join(out)


# ---- splitting ------------------------------------------------------------------------------------
def _split(blocks: list[tuple[str, str]], notes: list) -> list[tuple[str, str]]:
    """blocks: ('h', title) or ('p', markdown). Returns [(title, markdown body)]."""
    chapters: list[list] = []
    opening: list[str] = []
    for kind, val in blocks:
        if kind == "h":
            chapters.append([val, []])
        elif chapters:
            chapters[-1][1].append(val)
        else:
            opening.append(val)
    words = len(" ".join(opening).split())
    if not chapters:
        return [("", "\n\n".join(opening))] if opening else []
    if words >= SHORT_OPENING:
        chapters.insert(0, ["Opening", opening])
        notes.append(f"text before the first chapter heading ({words} words) became a chapter called 'Opening'; rename it if you like")
    elif opening:
        notes.append(f"skipped {words} words before the first chapter heading (looks like a title page)")
    return [(t, "\n\n".join(b)) for t, b in chapters]


def _split_lines(text: str, notes: list, split: bool) -> list[tuple[str, str]]:
    blocks = []
    for line in re.split(r"\n\s*\n|\n", text.strip()):
        line = " ".join(line.split())
        if not line:
            continue
        if split and SPLIT_LINE.match(line) and len(line) < 80:
            blocks.append(("h", line))
        else:
            blocks.append(("p", "* * *" if SCENE_BREAK.match(line) else _md_escape(line)))
    return _split(blocks, notes)


# ---- Google Docs exports -----------------------------------------------------------------------
def _docx_blocks(p: Path, split: bool) -> list[tuple[str, str]]:
    import docx
    blocks = []
    for para in docx.Document(str(p)).paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style = (para.style.name or "").lower() if para.style is not None else ""
        if split and style in ("title", "heading 1"):
            blocks.append(("h", text))
        elif style.startswith("heading") or style in ("title", "subtitle"):
            blocks.append(("p", "## " + text))
        elif SCENE_BREAK.match(text):
            blocks.append(("p", "* * *"))
        else:
            parts = []
            for r in para.runs:
                t = r.text
                if not t:
                    continue
                if t.strip() and r.bold:
                    t = f"**{t.strip()}**" + (" " if t.endswith(" ") else "")
                if t.strip() and r.italic:
                    t = f"*{t.strip()}*" + (" " if t.endswith(" ") else "")
                parts.append(t)
            blocks.append(("p", _md_escape(" ".join("".join(parts).split()))))
    return blocks


class _HTMLBlocks(HTMLParser):
    """Google Docs 'Web page' export: h1 = chapter; p/h2-h6/li = paragraphs; italic/bold kept."""

    def __init__(self, split: bool):
        super().__init__(convert_charrefs=True)
        self.split, self.blocks, self.buf, self.tag = split, [], [], None
        self.skip = 0
        self.css_italic: set[str] = set()
        self.css_bold: set[str] = set()
        self.style_stack: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("style", "script", "title", "head"):
            self.skip += 1
            return
        if tag in ("p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "div") and self.tag is None:
            self.tag, self.buf = tag, []
        elif tag in ("em", "i") or tag == "span" and (set((a.get("class") or "").split()) & self.css_italic or "italic" in (a.get("style") or "")):
            self.buf.append("*")
            self.style_stack.append("*")
            return
        elif tag in ("strong", "b") or tag == "span" and (set((a.get("class") or "").split()) & self.css_bold or re.search(r"font-weight:\s*(700|bold)", a.get("style") or "")):
            self.buf.append("**")
            self.style_stack.append("**")
            return
        elif tag == "br":
            self.buf.append(" ")
        if tag == "span":
            self.style_stack.append("")

    def handle_endtag(self, tag):
        if tag in ("style", "script", "title", "head"):
            self.skip = max(0, self.skip - 1)
            return
        if tag in ("em", "i", "strong", "b", "span") and self.style_stack:
            m = self.style_stack.pop()
            if m:
                self.buf.append(m)
            return
        if tag == self.tag:
            text = " ".join("".join(self.buf).split())
            text = re.sub(r"(\*+)\s*\1", "", text).strip()  # empty or adjacent markers
            if text.strip("* "):
                if tag == "h1" and self.split:
                    self.blocks.append(("h", text.strip("* ")))
                elif tag.startswith("h"):
                    self.blocks.append(("p", "## " + text.strip("* ")))
                elif SCENE_BREAK.match(text.replace("\\*", "*")):
                    self.blocks.append(("p", "* * *"))
                else:
                    self.blocks.append(("p", _md_escape(text)))
            self.tag, self.buf = None, []

    def handle_data(self, data):
        if self.skip:
            if "{" in data:  # Google Docs puts italic/bold in CSS classes: .c3{font-style:italic}
                for cls, body in re.findall(r"\.([\w-]+)\s*\{([^}]*)\}", data):
                    if "font-style:italic" in body.replace(" ", ""):
                        self.css_italic.add(cls)
                    if re.search(r"font-weight:\s*(700|bold)", body):
                        self.css_bold.add(cls)
            return
        if self.tag is not None:
            self.buf.append(data.replace("*", "\\*"))


def _html_blocks(src: str, split: bool) -> list[tuple[str, str]]:
    p = _HTMLBlocks(split)
    p.feed(src)
    return p.blocks


def _read_html(p: Path, notes: list) -> str:
    if p.suffix.lower() == ".zip":
        with zipfile.ZipFile(p) as z:
            pages = [n for n in z.namelist() if n.lower().endswith((".html", ".htm"))]
            if not pages:
                raise ConfigError(f"{p.name} has no .html file inside")
            if any(n.lower().startswith("images/") for n in z.namelist()):
                notes.append("images in the Google Docs export were not imported; add them to images/ by hand")
            return z.read(pages[0]).decode("utf-8", "replace")
    return p.read_text(encoding="utf-8", errors="replace")


def _md_blocks(src: str, split: bool) -> list[tuple[str, str]]:
    blocks, para = [], []
    src = src.lstrip("\ufeff")
    for line in src.splitlines() + [""]:
        m = re.match(r"^#\s+(.+?)\s*#*\s*$", line)
        if (m and split) or not line.strip():
            if para:
                blocks.append(("p", "\n".join(para)))
                para = []
            if m and split:
                blocks.append(("h", html.unescape(m.group(1).strip("* "))))
            continue
        para.append("## " + m.group(1) if m else line)
    return blocks


# ---- Scrivener -------------------------------------------------------------------------------
def _scriv_root(source: Path) -> tuple[Path, Path]:
    source = Path(source)
    if source.suffix.lower() == ".scrivx":
        return source.parent, source
    found = sorted(source.glob("*.scrivx"))
    if not found:
        raise ConfigError(f"no .scrivx file inside {source}")
    return source, found[0]


def _scriv_text(root: Path, item: ET.Element) -> str:
    uid, oid = item.get("UUID") or "", item.get("ID") or ""
    for f in (root / "Files" / "Data" / uid / "content.rtf", root / "Files" / "Docs" / f"{oid}.rtf"):
        if (uid or oid) and f.is_file():
            return rtf_text(f.read_text(encoding="utf-8", errors="replace"))
    return ""


def _included(item: ET.Element) -> bool:
    flag = item.findtext("MetaData/IncludeInCompile")
    return (flag or "Yes").strip().lower() != "no"


def scrivener_chapters(source: Path, notes: list) -> list[tuple[str, str]]:
    root, scrivx = _scriv_root(source)
    tree = ET.parse(scrivx)
    binder = tree.getroot().find("Binder")
    if binder is None:
        raise ConfigError(f"{scrivx.name} has no Binder")
    draft = next((b for b in binder.findall("BinderItem") if b.get("Type") == "DraftFolder"), None)
    if draft is None:
        raise ConfigError("no Draft / Manuscript folder in the Scrivener binder")
    skipped = 0

    def collect(item: ET.Element) -> list[str]:
        nonlocal skipped
        parts = []
        if not _included(item):
            skipped += 1
            return parts
        t = _scriv_text(root, item).strip()
        if t:
            parts.append(text_to_md(t))
        for child in item.findall("Children/BinderItem"):
            parts += collect(child)
        return parts

    out = []
    for item in draft.findall("Children/BinderItem"):
        if not _included(item):
            skipped += 1
            continue
        title = (item.findtext("Title") or "").strip() or "Untitled"
        parts = collect(item)
        body = "\n\n* * *\n\n".join(p for p in parts if p.strip())
        if body.strip():
            out.append((title, body))
        else:
            notes.append(f"skipped empty binder item '{title}'")
    if skipped:
        notes.append(f"skipped {skipped} binder item(s) marked 'Include in Compile: No'")
    return out


# ---- main entry -------------------------------------------------------------------------------
def read_chapters(source: str | Path, split: bool = True) -> tuple[str, list[tuple[str, str]], list[str]]:
    """(kind, [(title, markdown)], notes) for a source. Nothing is written."""
    source = Path(source).expanduser()
    if not source.exists():
        raise ConfigError(f"not found: {source}")
    kind, notes = detect(source), []
    if kind == "scrivener":
        chs = scrivener_chapters(source, notes)
    elif kind == "docx":
        chs = _split(_docx_blocks(source, split), notes)
    elif kind == "html":
        chs = _split(_html_blocks(_read_html(source, notes), split), notes)
    elif kind == "md":
        chs = _split(_md_blocks(source.read_text(encoding="utf-8", errors="replace"), split), notes)
    else:
        raw = source.read_text(encoding="utf-8", errors="replace")
        chs = _split_lines(rtf_text(raw) if kind == "rtf" else raw, notes, split)
    if not chs:
        raise ConfigError(f"no text found in {source.name}")
    if len(chs) == 1 and not chs[0][0]:
        chs = [(source.stem.replace("_", " ").replace("-", " ").strip().title() or "Chapter One", chs[0][1])]
        if split and kind != "scrivener":
            notes.append("no chapter headings found, so everything went into one chapter. "
                         "In Google Docs, style each chapter title as Heading 1, then export again")
    return kind, chs, notes


def import_manuscript(source: str | Path, dest: str | Path, split: bool = True) -> dict:
    """Write numbered NN-slug.md chapter files into dest (created if needed). Never overwrites a file;
    numbering continues after chapter files already in dest."""
    from .profile import book_slug
    kind, chs, notes = read_chapters(source, split)
    dest = Path(dest).expanduser()
    dest.mkdir(parents=True, exist_ok=True)
    start = len(find_files(dest))
    files = []
    for i, (title, body) in enumerate(chs, start + 1):
        base = f"{i:02d}-{book_slug(title)[:50] or 'chapter'}"
        target, n = dest / f"{base}.md", 2
        while target.exists():
            target, n = dest / f"{base}-{n}.md", n + 1
        safe_title = title.replace("\n", " ").strip()
        target.write_text(f"# {safe_title}\n\n{body.strip()}\n", encoding="utf-8")
        files.append(target)
    return {"kind": kind, "files": files, "notes": notes, "words": sum(len(b.split()) for _t, b in chs)}
