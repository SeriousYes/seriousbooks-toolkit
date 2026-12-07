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
    if (marker or "").strip().lower() in ("blank", "space", "empty"):
        return '<p class="sb">&#160;</p>'
    return f'<p class="sb">{esc(marker)}</p>'


# ```kind Title ... ``` (or ::: kind Title ... :::) blocks: in-world letters and LitRPG boxes
LETTER_WORDS = ("letter", "text")
FENCE_RE = re.compile(r"(?ms)^(```|:::)[ \t]*([A-Za-z0-9_-]*)([^\n]*)\n(.*?)^\1[ \t]*$")


def _is_box_word(word: str) -> bool:
    from . import statbox
    return bool(statbox.kind_of(word))


def format_fence(kind: str, text: str, info: str = "") -> str:
    """Styled HTML for LitRPG boxes (system, stats, quest, levelup, skill, item) and in-world letters/texts."""
    from . import statbox
    if kind == "letter" or (kind or "").lower() in LETTER_WORDS:
        paras = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()] or [text.strip()]
        inner = "".join(f"<p>{esc(' '.join(p.splitlines()))}</p>" for p in paras)
        return f'<div class="letter">{inner}</div>'
    return statbox.to_epub_html(statbox.parse_box(statbox.kind_of(kind) or "system", info, text))


def fence_to_html(m: re.Match) -> str | None:
    """HTML for a fence match, or None when it is not one of ours (an ordinary code fence)."""
    from . import statbox
    word = m.group(2) or ""
    if word.lower() in LETTER_WORDS or statbox.kind_of(word):
        return format_fence(word, m.group(4), m.group(3))
    return None


def extract_fences(src: str) -> tuple[str, list[str]]:
    """Swap our fenced blocks for @@FENCEn@@ markers; returns (text, [html...])."""
    fences: list[str] = []

    def _grab(m):
        h = fence_to_html(m)
        if h is None:
            return m.group(0)
        fences.append(h)
        return f"\n\n@@FENCE{len(fences) - 1}@@\n\n"

    return FENCE_RE.sub(_grab, src), fences


def put_fences(h: str, fences: list[str]) -> str:
    for i, block in enumerate(fences):
        h = h.replace(f"<p>@@FENCE{i}@@</p>", block).replace(f"@@FENCE{i}@@", block)
    return h


def md_block(src: str, scene_break: str = "* * *") -> str:
    """Markdown to XHTML fragment. A line of *** / --- / * * * becomes a scene break.

    Fenced blocks tagged letter/text or a LitRPG kind (system, stats, quest, levelup, skill, item)
    become styled boxes (not <pre><code>). ``:::`` works the same as three backticks.
    """
    src, fences = extract_fences(src.replace("\r\n", "\n"))
    src = re.sub(r"(?m)^[ \t]*(\*[ \t]*\*[ \t]*\*|-{3,}|\*{3,})[ \t]*$", "\n@@SB@@\n", src)
    h = markdown.markdown(src, extensions=["smarty", "tables", "fenced_code"], output_format="xhtml")
    h = xml_safe(h).replace("<p>@@SB@@</p>", sb_html(scene_break))
    return put_fences(h, fences)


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
    src, fences = extract_fences(src.lstrip("\ufeff").strip().replace("\r\n", "\n"))
    blocks = [b.strip() for b in re.split(r"\n\s*\n", src) if b.strip()]
    title = ""
    if len(blocks) > 1 and "\n" not in blocks[0] and len(blocks[0]) < 100 and not blocks[0].startswith("@@FENCE"):
        title = blocks.pop(0).lstrip("# ").strip()
    out = [sb_html(sb) if SCENE_BREAK.match(b) else "<p>" + esc(" ".join(b.split("\n"))) + "</p>" for b in blocks]
    h = put_fences("\n".join(out), fences)
    return Chapter(title or _title_from_name(p), h, _plain(h), p, bool(title))


def _docx(p: Path, sb: str) -> Chapter:
    import docx  # lazy

    d = docx.Document(str(p))
    title, out = "", []
    box_lines: list[str] | None = None      # collecting a ```kind / ::: box, one Word paragraph per line
    box_open: re.Match | None = None
    for para in d.paragraphs:
        text = para.text.strip()
        if box_lines is not None:
            if text in ("```", ":::"):
                m = box_open
                out.append(format_fence(m.group(2), "\n".join(box_lines), m.group(3)))
                box_lines, box_open = None, None
            else:
                box_lines.extend(para.text.splitlines() or [""])
            continue
        mo = re.match(r"^(```|:::)[ \t]*([A-Za-z0-9_-]+)(.*)$", text)
        if mo and (mo.group(2).lower() in LETTER_WORDS or _is_box_word(mo.group(2))):
            box_lines, box_open = [], mo
            continue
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
    if box_lines is not None and box_open is not None:      # a box left open at the end still gets drawn
        out.append(format_fence(box_open.group(2), "\n".join(box_lines), box_open.group(3)))
    h = "\n".join(out)
    return Chapter(title or _title_from_name(p), h, _plain(h), p, bool(title))


def load_chapter(p: Path, scene_break: str = "* * *") -> Chapter:
    ext = p.suffix.lower()
    if ext == ".docx":
        return _docx(p, scene_break)
    src = p.read_text(encoding="utf-8")
    return _md(src, p, scene_break) if ext in (".md", ".markdown") else _txt(src, p, scene_break)


def load_chapter_text(name: str, data: bytes, scene_break: str = "* * *") -> Chapter:
    """Like load_chapter, from a file name and its bytes (nothing is read from disk for .md/.txt)."""
    p = Path(name)
    if p.suffix.lower() == ".docx":
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            q = Path(d) / "x.docx"
            q.write_bytes(data)
            return _docx(q, scene_break)
    src = data.decode("utf-8", "replace")
    return _md(src, p, scene_break) if p.suffix.lower() in (".md", ".markdown") else _txt(src, p, scene_break)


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


PLACEHOLDER_TEXT = "start writing here"


def is_placeholder(p: Path) -> bool:
    """True for the stub chapter `seriousbooks init` writes (short file containing 'Start writing here')."""
    if p.suffix.lower() not in (".md", ".markdown", ".txt"):
        return False
    try:
        src = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    return len(src.split()) < 40 and PLACEHOLDER_TEXT in src.lower()


def chapter_files(folder: Path, interludes: bool = True) -> tuple[list[Path], list[Path]]:
    """(chapter files to use, placeholder files skipped). A placeholder is skipped only when real chapters exist;
    when the folder holds nothing else the placeholder is returned in the skipped list and the files list is empty."""
    files = [f for f in find_files(folder) if interludes or "interlude" not in f.stem.lower()]
    skipped = [f for f in files if is_placeholder(f)]
    return [f for f in files if f not in skipped], skipped


def load_chapters(folder: Path, scene_break: str = "* * *", interludes: bool = True, warnings: list | None = None) -> list[Chapter]:
    """Load chapters. Placeholder stubs from `init` are skipped (with a warning) when real chapters exist,
    and are an error when they are all there is."""
    if not folder.is_dir():
        raise FileNotFoundError(f"chapters folder not found: {folder}")
    files, skipped = chapter_files(folder, interludes)
    if not files:
        if skipped:
            raise FileNotFoundError(
                f"{folder} only holds the placeholder chapter {skipped[0].name} made by `seriousbooks init`. "
                "Replace it with your first chapter (or add real chapter files) before building")
        raise FileNotFoundError(f"no .md/.txt/.docx chapter files in {folder}")
    if skipped and warnings is not None:
        warnings.append("skipped placeholder chapter(s) from `init`: " + ", ".join(f.name for f in skipped)
                        + " (delete them to silence this warning)")
    return [load_chapter(f, scene_break) for f in files]
