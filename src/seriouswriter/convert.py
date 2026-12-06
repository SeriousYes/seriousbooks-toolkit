"""Source files (.md, .txt, .docx) to (title, XHTML body)."""
from __future__ import annotations

import html
import re
from dataclasses import dataclass
from pathlib import Path

import markdown

EXTS = (".md", ".markdown", ".txt", ".docx")
SCENE_BREAK = re.compile(r"^\s*(\*\s*\*\s*\*|-{3,}|\*{3,}|#|~{3,}|⁂)\s*$")
_XML_ENTS = {"amp", "lt", "gt", "quot", "apos"}


@dataclass
class Chapter:
    title: str
    body: str            # XHTML fragment, without the <h1>
    text: str            # plain text (word counts, Grok)
    source: Path | None
    explicit_title: bool = True   # False when the title was guessed from the file name


def esc(s: str) -> str:
    return html.escape(s, quote=False)


def xml_safe(h: str) -> str:
    """XHTML only knows 5 named entities; turn others (&ldquo; &nbsp;) into characters."""
    return re.sub(r"&([A-Za-z][A-Za-z0-9]*);",
                  lambda m: m.group(0) if m.group(1) in _XML_ENTS else html.unescape(m.group(0)), h)


def _plain(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", fragment))


def _title_from_name(p: Path) -> str:
    name = re.sub(r"^\d+[\s._-]*", "", p.stem).replace("_", " ").replace("-", " ").strip()
    return name.title() or p.stem


def sb_html(marker: str) -> str:
    return f'<p class="sb">{esc(marker)}</p>'


def md_block(src: str, scene_break: str = "* * *") -> str:
    """Markdown to XHTML fragment. A line of *** / --- / * * * becomes a scene break."""
    src = re.sub(r"(?m)^[ \t]*(\*[ \t]*\*[ \t]*\*|-{3,}|\*{3,})[ \t]*$", "\n@@SB@@\n", src)
    h = markdown.markdown(src, extensions=["smarty", "tables", "fenced_code"], output_format="xhtml")
    return xml_safe(h).replace("<p>@@SB@@</p>", sb_html(scene_break))


def _md(src: str, p: Path, sb: str) -> Chapter:
    lines = src.lstrip("\ufeff").strip().split("\n")
    title = ""
    if lines and re.match(r"^#\s+\S", lines[0]):
        title = lines[0].lstrip("#").strip()
        lines = lines[1:]
    h = md_block("\n".join(lines), sb)
    return Chapter(title or _title_from_name(p), h, _plain(h), p, bool(title))


def _txt(src: str, p: Path, sb: str) -> Chapter:
    # First line is the title when it is followed by a blank line.
    blocks = [b.strip() for b in re.split(r"\n\s*\n", src.lstrip("\ufeff").strip()) if b.strip()]
    title = ""
    if len(blocks) > 1 and "\n" not in blocks[0] and len(blocks[0]) < 100:
        title = blocks.pop(0).lstrip("# ").strip()
    out = [sb_html(sb) if SCENE_BREAK.match(b) else "<p>" + esc(" ".join(b.split("\n"))) + "</p>" for b in blocks]
    h = "\n".join(out)
    return Chapter(title or _title_from_name(p), h, _plain(h), p, bool(title))


def _docx(p: Path, sb: str) -> Chapter:
    import docx  # lazy

    d = docx.Document(str(p))
    title, out = "", []
    for para in d.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style = (para.style.name or "").lower() if para.style is not None else ""
        if style in ("title", "heading 1") and not title:
            title = text
        elif style.startswith("heading"):
            out.append(f"<h2>{esc(text)}</h2>")
        elif SCENE_BREAK.match(text):
            out.append(sb_html(sb))
        else:
            parts = []
            for r in para.runs:
                t = esc(r.text)
                if t:
                    t = f"<strong>{t}</strong>" if r.bold else t
                    t = f"<em>{t}</em>" if r.italic else t
                    parts.append(t)
            out.append("<p>" + "".join(parts) + "</p>")
    h = "\n".join(out)
    return Chapter(title or _title_from_name(p), h, _plain(h), p, bool(title))


def load_chapter(p: Path, scene_break: str = "* * *") -> Chapter:
    ext = p.suffix.lower()
    if ext == ".docx":
        return _docx(p, scene_break)
    src = p.read_text(encoding="utf-8")
    return _md(src, p, scene_break) if ext in (".md", ".markdown") else _txt(src, p, scene_break)


def find_files(folder: Path) -> list[Path]:
    """Source files in a folder, natural order (ch2 before ch10)."""
    files = [f for f in folder.iterdir()
             if f.is_file() and f.suffix.lower() in EXTS and not f.name.startswith(("~$", "."))]
    return sorted(files, key=lambda f: [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", f.name)])


def find_one(folder: Path, stem: str) -> Path | None:
    """folder/<stem>.md|.txt|.docx if present."""
    for ext in EXTS:
        if (folder / f"{stem}{ext}").is_file():
            return folder / f"{stem}{ext}"
    return None


def load_chapters(folder: Path, scene_break: str = "* * *", interludes: bool = True) -> list[Chapter]:
    if not folder.is_dir():
        raise FileNotFoundError(f"chapters folder not found: {folder}")
    files = [f for f in find_files(folder) if interludes or "interlude" not in f.stem.lower()]
    if not files:
        raise FileNotFoundError(f"no .md/.txt/.docx chapter files in {folder}")
    return [load_chapter(f, scene_break) for f in files]
