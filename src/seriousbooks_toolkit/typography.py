"""Typography: named themes, bundled SIL OFL fonts, EPUB CSS and print parameters.

EPUB uses only relative units. By default (respect_reader: true) body font size and
line height are left alone so Kindle readers can keep their own settings (KDP
reflowable text guidelines). Headings, scene breaks, letters and stat boxes may
be styled more freely. Fonts are embedded; obfuscation is not used.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

import yaml

from .config import Book, ConfigError
from .profile import config_dir


def esc(s: str) -> str:
    return html.escape(s, quote=False).replace('"', "").replace("'", "")

FACES = ("regular", "italic", "bold", "bolditalic")
BUNDLED = {
    "eb-garamond": {"name": "EB Garamond", "license": "SIL OFL 1.1"},
    "libre-baskerville": {"name": "Libre Baskerville", "license": "SIL OFL 1.1"},
    "crimson-pro": {"name": "Crimson Pro", "license": "SIL OFL 1.1"},
    "merriweather": {"name": "Merriweather", "license": "SIL OFL 1.1"},
    "source-sans-3": {"name": "Source Sans 3", "license": "SIL OFL 1.1"},
}
# Named themes. Authors override any key under typography: in book.yaml, or drop a YAML file
# in themes/ (the book folder) or ~/.config/.../themes/.
THEMES: dict[str, dict] = {
    "classic": {
        "body_font": "eb-garamond", "heading_font": "eb-garamond", "chapter_font": "eb-garamond",
        "size": "1em", "print_size": 11, "line_height": 1.5, "paragraph": "indent", "indent": "1.2em",
        "first_no_indent": True, "align": "justify", "hyphenate": True, "respect_reader": True,
        "chapter": {"number": "none", "show_title": True, "ornament": "", "sink": "2em"},
        "drop_cap": False, "first_line_small_caps": False, "scene_break": "* * *",
    },
    "modern": {
        "body_font": "source-sans-3", "heading_font": "source-sans-3", "chapter_font": "source-sans-3",
        "size": "1em", "print_size": 11, "line_height": 1.45, "paragraph": "block", "indent": "0",
        "first_no_indent": True, "align": "left", "hyphenate": False, "respect_reader": True,
        "chapter": {"number": "numeral", "show_title": True, "ornament": "", "sink": "1.5em"},
        "drop_cap": False, "first_line_small_caps": False, "scene_break": "* * *",
    },
    "fantasy": {
        "body_font": "crimson-pro", "heading_font": "eb-garamond", "chapter_font": "eb-garamond",
        "size": "1em", "print_size": 11.5, "line_height": 1.55, "paragraph": "indent", "indent": "1.3em",
        "first_no_indent": True, "align": "justify", "hyphenate": True, "respect_reader": True,
        "chapter": {"number": "word", "show_title": True, "ornament": "❧", "sink": "2.5em"},
        "drop_cap": True, "first_line_small_caps": True, "scene_break": "⁂",
    },
    "thriller": {
        "body_font": "merriweather", "heading_font": "merriweather", "chapter_font": "merriweather",
        "size": "1em", "print_size": 10.5, "line_height": 1.4, "paragraph": "indent", "indent": "1.1em",
        "first_no_indent": True, "align": "left", "hyphenate": False, "respect_reader": True,
        "chapter": {"number": "numeral", "show_title": True, "ornament": "", "sink": "1.2em"},
        "drop_cap": False, "first_line_small_caps": False, "scene_break": "#",
    },
    "minimal": {
        "body_font": "libre-baskerville", "heading_font": "libre-baskerville", "chapter_font": "libre-baskerville",
        "size": "1em", "print_size": 11, "line_height": 1.5, "paragraph": "indent", "indent": "1.2em",
        "first_no_indent": True, "align": "justify", "hyphenate": True, "respect_reader": True,
        "chapter": {"number": "none", "show_title": True, "ornament": "", "sink": "1.8em"},
        "drop_cap": False, "first_line_small_caps": False, "scene_break": "blank",
    },
}
_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_FIXED = re.compile(r"(px|pt|cm|mm|in|pc)\b", re.I)


def _words(n: int) -> str:
    if n < 20:
        return _ONES[n]
    if n < 100:
        t, r = divmod(n, 10)
        return _TENS[t - 2] + (f"-{_ONES[r]}" if r else "")
    if n < 200:
        return "one hundred" + (f" {_words(n - 100)}" if n > 100 else "")
    return str(n)


def format_chapter_number(n: int, style: str) -> str:
    style = (style or "none").lower()
    if style in ("none", "off", "false"):
        return ""
    if style in ("roman", "i"):
        vals = ((100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"))
        out, x = [], n
        for v, s in vals:
            out.append(s * (x // v))
            x %= v
        return f"Chapter {''.join(out)}"
    if style in ("word", "words"):
        return f"Chapter {_words(n).title()}"
    return f"Chapter {n}"


def _deep(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = _deep(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def _rel_unit(value, field: str) -> str:
    s = str(value).strip() or "1em"
    if _FIXED.search(s):
        raise ConfigError(f"typography.{field} must use a relative unit (em, rem, %), not a fixed size like px or pt: {s}")
    return s


@dataclass
class Face:
    family: str
    paths: dict[str, Path]          # regular/italic/bold/bolditalic -> file
    bundled: bool
    license: str = ""


@dataclass
class Typography:
    theme: str
    body: Face
    heading: Face
    chapter: Face
    size: str = "1em"
    print_size: float = 11.0
    line_height: float = 1.5
    paragraph: str = "indent"
    indent: str = "1.2em"
    first_no_indent: bool = True
    align: str = "justify"
    hyphenate: bool = True
    respect_reader: bool = True
    number_style: str = "none"
    show_title: bool = True
    ornament: str = ""
    sink: str = "2em"
    drop_cap: bool = False
    first_line_small_caps: bool = False
    scene_break: str = "* * *"
    margin_top: float | None = None      # inches; None = derive from trim
    margin_bottom: float | None = None
    margin_outer: float | None = None
    warnings: list[str] = field(default_factory=list)
    raw: dict = field(default_factory=dict)

    @property
    def enabled(self) -> bool:
        return True


def bundled_dir(fid: str) -> Path:
    return Path(str(resources.files("seriousbooks_toolkit").joinpath("fonts") / fid))


def theme_search_paths(book: Book | None = None) -> list[Path]:
    paths = []
    if book:
        paths.append(book.base / "themes")
    paths.append(config_dir() / "themes")
    return paths


def load_theme_file(name: str, book: Book | None = None) -> dict | None:
    for folder in theme_search_paths(book):
        for cand in (folder / f"{name}.yaml", folder / f"{name}.yml"):
            if cand.is_file():
                data = yaml.safe_load(cand.read_text(encoding="utf-8")) or {}
                if not isinstance(data, dict):
                    raise ConfigError(f"theme file {cand} must be a mapping")
                return data
    return None


def _resolve_face(spec, book: Book | None, custom: dict, warnings: list[str], field: str) -> Face:
    """spec is a bundled id, a family name, a path, or {regular: path, ...}."""
    if isinstance(spec, dict):
        paths = {}
        for k in FACES:
            v = spec.get(k) or spec.get({"bolditalic": "bold_italic"}.get(k, k))
            if v:
                p = Path(str(v))
                if not p.is_absolute() and book:
                    p = book.base / p
                if not p.is_file():
                    raise ConfigError(f"typography.{field}.{k} not found: {p}")
                if p.suffix.lower() not in (".ttf", ".otf"):
                    raise ConfigError(f"typography.{field}.{k} must be a .ttf or .otf file")
                paths[k] = p
        if "regular" not in paths:
            raise ConfigError(f"typography.{field} needs at least a regular .ttf/.otf")
        warnings.append(f"Custom font for {field}: confirm you have the right to embed it in an ebook and keep its license with the project.")
        return Face(str(spec.get("name") or paths["regular"].stem), paths, False, str(spec.get("license") or ""))
    key = str(spec or "eb-garamond").strip()
    slug = key.lower().replace(" ", "-")
    if slug in custom:
        return _resolve_face(custom[slug] if isinstance(custom[slug], dict) else {"regular": custom[slug], "name": key},
                             book, {}, warnings, field)
    if slug in BUNDLED:
        d = bundled_dir(slug)
        paths = {"regular": d / "Regular.ttf", "italic": d / "Italic.ttf", "bold": d / "Bold.ttf", "bolditalic": d / "BoldItalic.ttf"}
        paths = {k: p for k, p in paths.items() if p.is_file()}
        if "regular" not in paths:
            raise ConfigError(f"bundled font files missing for {slug} (package data not installed?)")
        if "bolditalic" not in paths:
            warnings.append(f"{BUNDLED[slug]['name']} has no Bold Italic face; italic or bold will be used in its place.")
        return Face(BUNDLED[slug]["name"], paths, True, BUNDLED[slug]["license"])
    # a bare path
    p = Path(key)
    if book and not p.is_absolute():
        p = book.base / p
    if p.is_file():
        return _resolve_face({"regular": str(p)}, book, custom, warnings, field)
    raise ConfigError(f"unknown font {key!r} for typography.{field}. Bundled: {', '.join(BUNDLED)}. "
                      "Or give a .ttf/.otf path, or define it under typography.fonts.")


def resolve(book: Book | None = None, data: dict | None = None) -> Typography | None:
    """None when the book has no typography: key (keeps the default stylesheet only)."""
    raw = data if data is not None else ((book.data.get("typography") if book else None) or None)
    if raw is None:
        return None
    if isinstance(raw, str):
        raw = {"theme": raw}
    if not isinstance(raw, dict):
        raise ConfigError("typography: must be a mapping or a theme name")
    name = str(raw.get("theme") or "classic").strip()
    base = dict(THEMES.get(name) or {})
    if not base:
        loaded = load_theme_file(name, book)
        if loaded is None:
            raise ConfigError(f"unknown typography theme {name!r}. Built-in: {', '.join(THEMES)}. "
                              "Or save themes/<name>.yaml in the book folder or your user config themes/ directory.")
        base = _deep(THEMES["classic"], loaded)
    cfg = _deep(base, {k: v for k, v in raw.items() if k not in ("theme", "fonts")})
    ch = cfg.get("chapter") if isinstance(cfg.get("chapter"), dict) else {}
    warnings: list[str] = []
    custom = raw.get("fonts") or {}
    if not isinstance(custom, dict):
        raise ConfigError("typography.fonts must be a mapping of names to faces or files")
    body = _resolve_face(cfg.get("body_font"), book, custom, warnings, "body_font")
    heading = _resolve_face(cfg.get("heading_font") or cfg.get("body_font"), book, custom, warnings, "heading_font")
    chapter = _resolve_face(cfg.get("chapter_font") or cfg.get("heading_font") or cfg.get("body_font"),
                            book, custom, warnings, "chapter_font")
    para = str(cfg.get("paragraph") or "indent").lower()
    if para not in ("indent", "block"):
        raise ConfigError("typography.paragraph must be 'indent' or 'block'")
    align = str(cfg.get("align") or "justify").lower()
    if align not in ("justify", "left"):
        raise ConfigError("typography.align must be 'justify' or 'left'")
    def inch(v, field):
        if v in (None, ""):
            return None
        s = str(v).strip().lower().replace("inches", "").replace("inch", "").replace("in", "").strip()
        try:
            return float(s)
        except ValueError as e:
            raise ConfigError(f"typography.{field} must be a number of inches") from e
    return Typography(
        theme=name, body=body, heading=heading, chapter=chapter,
        size=_rel_unit(cfg.get("size") or "1em", "size"),
        print_size=float(cfg.get("print_size") or 11),
        line_height=float(cfg.get("line_height") or 1.5),
        paragraph=para, indent=_rel_unit(cfg.get("indent") or "1.2em", "indent"),
        first_no_indent=bool(cfg.get("first_no_indent", True)),
        align=align, hyphenate=bool(cfg.get("hyphenate", True)),
        respect_reader=bool(cfg.get("respect_reader", True)),
        number_style=str(ch.get("number") or "none"),
        show_title=bool(ch.get("show_title", True)),
        ornament=str(ch.get("ornament") or ""),
        sink=_rel_unit(ch.get("sink") or "2em", "chapter.sink"),
        drop_cap=bool(cfg.get("drop_cap", False)),
        first_line_small_caps=bool(cfg.get("first_line_small_caps", False)),
        scene_break=str(
            raw["scene_break"] if "scene_break" in raw
            else (book.data["scene_break"] if book and book.data.get("scene_break") else cfg.get("scene_break") or "* * *")
        ),
        margin_top=inch(cfg.get("margin_top"), "margin_top"),
        margin_bottom=inch(cfg.get("margin_bottom"), "margin_bottom"),
        margin_outer=inch(cfg.get("margin_outer"), "margin_outer"),
        warnings=warnings, raw=cfg,
    )


def unique_faces(typo: Typography) -> list[Face]:
    out, seen = [], set()
    for f in (typo.body, typo.heading, typo.chapter):
        key = tuple(sorted((k, str(p)) for k, p in f.paths.items()))
        if key not in seen:
            seen.add(key)
            out.append(f)
    return out


def _font_face_css(face: Face) -> str:
    weight = {"regular": "400", "italic": "400", "bold": "700", "bolditalic": "700"}
    style = {"regular": "normal", "italic": "italic", "bold": "normal", "bolditalic": "italic"}
    blocks = []
    for k, p in face.paths.items():
        href = f"fonts/{_font_href(face, k)}"
        blocks.append(
            f'@font-face {{ font-family: "{esc(face.family)}"; font-style: {style[k]}; font-weight: {weight[k]}; '
            f'font-display: swap; src: url("{href}") format("truetype"); }}'
        )
    return "\n".join(blocks)


def _font_href(face: Face, which: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", face.family.lower()).strip("-")
    return f"{slug}-{which}{face.paths[which].suffix.lower()}"


def font_files(typo: Typography) -> list[tuple[str, bytes, str]]:
    """(href under OEBPS/, bytes, media-type) for every distinct face file."""
    out, seen = [], set()
    for face in unique_faces(typo):
        for which, path in face.paths.items():
            href = "fonts/" + _font_href(face, which)
            if href in seen:
                continue
            seen.add(href)
            mt = "font/otf" if path.suffix.lower() == ".otf" else "font/ttf"
            out.append((href, path.read_bytes(), mt))
    return out


def epub_css(typo: Typography) -> str:
    """Typography layer appended to the default stylesheet. Relative units only."""
    body, head, ch = typo.body.family, typo.heading.family, typo.chapter.family
    lines = ["/* typography theme: " + typo.theme + " */"]
    for face in unique_faces(typo):
        lines.append(_font_face_css(face))
    # Headings may use a chosen face. Body face is only applied when the author opts out of reader defaults.
    lines.append(f'h1, h2, h3, .title-page .book-title, .title-page .author {{ font-family: "{esc(head)}", serif; }}')
    lines.append(f'.ch-head, .ch-head h1, .ch-num, .ornament {{ font-family: "{esc(ch)}", serif; }}')
    if typo.align == "left":
        lines.append("p { text-align: left; }")
    else:
        lines.append("p { text-align: justify; }")
    if typo.hyphenate:
        lines.append("p { hyphens: auto; -webkit-hyphens: auto; }")
    if typo.paragraph == "block":
        lines.append("p { text-indent: 0; margin: 0 0 0.7em; }")
    else:
        lines.append(f"p {{ text-indent: {typo.indent}; margin: 0; }}")
    if typo.first_no_indent or typo.drop_cap or typo.first_line_small_caps:
        lines.append("h1 + p, h2 + p, .ch-head + p, p.first, p.sb + p, p.noindent { text-indent: 0; }")
    if typo.respect_reader:
        lines.append("/* body size and line-height left at reader defaults (KDP reflowable guidance) */")
    else:
        lines.append(f'body {{ font-family: "{esc(body)}", serif; font-size: {typo.size}; line-height: {typo.line_height}; }}')
        lines.append(f"p {{ line-height: {typo.line_height}; }}")
    sink = typo.sink
    lines.append(f".chapter .ch-head {{ text-align: center; margin-top: {sink}; margin-bottom: 1.5em; }}")
    lines.append(".chapter .ch-head h1 { page-break-before: avoid; margin: 0.3em 0 0; }")
    lines.append(".title-page h1, .title-page .book-title, .copyright h1, .copyright-title, "
                 ".dedication h1, .epigraph h1 { page-break-before: auto; }")
    lines.append(".ch-num { text-indent: 0; margin: 0 0 0.3em; letter-spacing: 0.06em; font-size: 0.95em; }")
    lines.append(".ornament { text-indent: 0; margin: 0 0 0.6em; font-size: 1.3em; }")
    if typo.drop_cap:
        lines.append(".chapter p.first::first-letter { float: left; font-size: 3.2em; line-height: 0.85; padding-right: 0.08em; "
                     f'font-family: "{esc(ch)}", serif; font-weight: bold; }}')
    if typo.first_line_small_caps:
        lines.append(".chapter p.first::first-line { font-variant: small-caps; letter-spacing: 0.04em; }")
    if typo.scene_break.lower() == "blank":
        lines.append("p.sb { margin: 1.6em 0; min-height: 1em; }")
    lines += [
        "blockquote { margin: 1.2em 1.2em; } blockquote p { text-indent: 0; font-style: italic; }",
        ".letter { margin: 1.2em 8%; padding: 0.4em 0 0.4em 0.8em; border-left: 0.12em solid currentColor; }",
        ".letter p { text-indent: 0; margin: 0 0 0.6em; font-style: italic; }",
        ".stats, .sys, .sheet { margin: 1em 0; padding: 0.5em 0.7em; border: 0.09em solid currentColor; }",
        ".stats .sl, .sys .sl, .sheet .sl { text-indent: 0; margin: 0; padding: 0.05em 0; font-size: 0.95em; }",
        ".stats .k { font-weight: bold; margin-right: 0.4em; }",
    ]
    return "\n".join(lines) + "\n"


def chapter_heading(title: str, number: int, typo: Typography) -> str:
    num = format_chapter_number(number, typo.number_style)
    parts = ['<header class="ch-head">']
    if typo.ornament:
        parts.append(f'<p class="ornament">{esc(typo.ornament)}</p>')
    if num:
        parts.append(f'<p class="ch-num">{esc(num)}</p>')
    if typo.show_title or not num:
        parts.append(f"<h1>{esc(title)}</h1>")
    parts.append("</header>")
    return "".join(parts)


def mark_first_paragraph(body: str) -> str:
    return re.sub(r"<p(?=>|\s)", '<p class="first"', body, count=1)


def print_margins(typo: Typography | None, trim_w: float, trim_h: float, gutter: float) -> tuple:
    """(top, bottom, inner, outer) in ReportLab points; trim_* already in points."""
    from reportlab.lib.units import inch
    top = (typo.margin_top if typo and typo.margin_top is not None else max(0.7, (trim_h / inch) * 0.08)) * inch
    bottom = (typo.margin_bottom if typo and typo.margin_bottom is not None else max(0.7, (trim_h / inch) * 0.08)) * inch
    outer = (typo.margin_outer if typo and typo.margin_outer is not None else max(0.5, (trim_w / inch) * 0.08)) * inch
    inner = gutter * inch + 0.125 * inch
    return (top, bottom, inner, outer)


def print_font_paths(typo: Typography, role: str = "body") -> list[str]:
    face = {"body": typo.body, "heading": typo.heading, "chapter": typo.chapter}[role]
    def get(*keys):
        for k in keys:
            if k in face.paths:
                return str(face.paths[k])
        return str(face.paths["regular"])
    return [get("regular"), get("bold"), get("italic"), get("bolditalic", "italic", "bold")]


def preview_document(typo: Typography, title: str = "Chapter Title") -> str:
    """Standalone HTML for the GUI live preview (base size is set on the preview canvas only)."""
    css = epub_css(typo)
    # Preview canvas uses a pixel base so em-based CSS is visible; the EPUB itself does not set a px font size.
    num = format_chapter_number(1, typo.number_style)
    head = chapter_heading(title, 1, typo)
    letter = '<div class="letter"><p>Dear Hobb,</p><p>The lamp is out. I have asked the gull, who has opinions.</p></div>'
    stats = '<div class="stats"><div class="sl"><span class="k">Name</span><span class="v">Wren Tolliver</span></div>' \
            '<div class="sl"><span class="k">Role</span><span class="v">Apprentice keeper</span></div></div>'
    sb = '<p class="sb">' + ("&#160;" if typo.scene_break.lower() == "blank" else esc(
        typo.scene_break if typo.scene_break.lower() != "blank" else "")) + "</p>"
    # inline fonts as data URIs so the preview does not need extra requests
    import base64
    extra = []
    for href, data, _mt in font_files(typo):
        b64 = base64.b64encode(data).decode("ascii")
        extra.append((href, f"data:font/ttf;base64,{b64}"))
    for href, data_uri in extra:
        css = css.replace(f'url("{href}")', f'url("{data_uri}")')
    return (
        "<!doctype html><html><head><meta charset='utf-8'><style>"
        "html,body{margin:0;padding:0;background:#f4f0e8;color:#222;}"
        "body{font-size:18px;line-height:1.5;padding:1.2em;max-width:40em;margin:0 auto;}"
        + css + "</style></head><body><section class='chapter'>" + head
        + '<p class="first">The lamp at the point went dark just after dusk, and the whole bay seemed to lean in and listen. '
        "Wren stood on the stair with a mug of tea and counted to ten before she trusted her feet to move.</p>"
        + sb + "<p>Below, the sea kept up its slow argument with the rocks.</p>"
        + letter + stats + "</section></body></html>"
    )
