"""LitRPG system boxes, stat sheets, quests and level-ups.

You write one simple block in a chapter (Markdown or plain text)::

    ```system Quest Complete
    Goblin Hunt: done
    Reward: 50 XP
    You have gained a level!
    ```

The same box is drawn four ways, from the one description below:

* EPUB (and the paperback PDF): a bordered box that only uses the reader's own text colour,
  so it works on e-ink, on a sepia page and in a dark-mode reader.
* Royal Road: a small table with its own background and text colours. Royal Road removes
  classes and most CSS when you save a chapter, but keeps inline background and text colours,
  so a mid-tone background with soft off-white text reads well in both its light and dark themes.
* Other HTML sites (AO3, Substack, Patreon): a plain block quote with bold labels, which survives
  almost any cleaner.
* Plain text (Scribble Hub, Wattpad and the rest): a few bracketed lines.

Nothing here reads a network or a key.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

# kind -> label, default title, accent colours for the Royal Road table (box, title bar, text)
KINDS: dict[str, dict] = {
    "system": {"label": "System message", "title": "", "bg": "#1c3557", "bar": "#122640", "fg": "#e4ecf7"},
    "stats": {"label": "Status sheet", "title": "", "bg": "#2d323a", "bar": "#20242b", "fg": "#e3e6ea"},
    "quest": {"label": "Quest", "title": "Quest", "bg": "#5a4217", "bar": "#3f2e0f", "fg": "#f3e7cc"},
    "levelup": {"label": "Level up", "title": "Level Up!", "bg": "#1d4a2b", "bar": "#133320", "fg": "#dff3e4"},
    "skill": {"label": "Skill", "title": "Skill", "bg": "#43275f", "bar": "#2f1a44", "fg": "#ece1f6"},
    "item": {"label": "Item", "title": "Item", "bg": "#164a4d", "bar": "#0f3436", "fg": "#dcf1f1"},
}
ALIASES = {
    "system": "system", "sys": "system", "notification": "system", "notice": "system", "alert": "system",
    "message": "system", "litrpg": "system",
    "stats": "stats", "stat": "stats", "sheet": "stats", "status": "stats", "character": "stats",
    "quest": "quest", "mission": "quest",
    "levelup": "levelup", "level-up": "levelup", "level_up": "levelup", "level": "levelup",
    "skill": "skill", "ability": "skill", "spell": "skill",
    "item": "item", "loot": "item",
}
STYLES = {
    "box": "A thin frame around the box (the default)",
    "double": "A double-line frame",
    "console": "A frame with a monospaced, terminal-like font",
    "plain": "No frame, just a rule down the left side",
}
DEFAULT_STYLE = "box"

_KEY_MAX = 40


@dataclass
class Box:
    kind: str = "system"
    title: str = ""
    style: str = ""                     # "" = use the book's default
    rows: list = field(default_factory=list)   # ("kv", key, value) ("msg", text) ("li", text) ("rule",)

    @property
    def label(self) -> str:
        return KINDS[self.kind]["label"]


def kind_of(word: str) -> str | None:
    return ALIASES.get((word or "").strip().lower())


def _esc(s: str) -> str:
    return html.escape(s, quote=False)


def _attr(s: str) -> str:
    return html.escape(s, quote=True)


# ---- parsing ------------------------------------------------------------------------
def parse_box(kind: str, info: str, body: str) -> Box:
    """kind = the word after the fence; info = the rest of the fence line; body = the lines inside."""
    box = Box(kind=kind)
    words = []
    for tok in (info or "").split():
        m = re.match(r"(?i)^style=([a-z]+)$", tok)
        if m and m.group(1).lower() in STYLES:
            box.style = m.group(1).lower()
        else:
            words.append(tok)
    title = " ".join(words).strip()
    lines = [ln.rstrip() for ln in body.strip("\n").splitlines()]
    while lines and not lines[0].strip():
        lines.pop(0)
    if not title and lines:
        first = lines[0].strip()
        m = re.match(r"^#+\s*(.+)$", first)
        if m:
            title = m.group(1).strip()
            lines.pop(0)
        elif re.match(r"^\[[^\]]+\]$", first) and len(lines) > 1:
            title = first[1:-1].strip()
            lines.pop(0)
        elif ":" not in first and len(first) <= 60 and len(lines) > 1 and not re.match(r"^([-*•]\s|-{3,}$)", first):
            title = first
            lines.pop(0)
    box.title = title or KINDS[kind]["title"]
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if re.match(r"^(-{3,}|_{3,}|={3,})$", line):
            box.rows.append(("rule",))
            continue
        m = re.match(r"^[-*•]\s+(.*)$", line)
        if m:
            box.rows.append(("li", m.group(1).strip()))
            continue
        if ":" in line:
            k, v = line.split(":", 1)
            k = k.strip()
            if k and len(k) <= _KEY_MAX and len(k.split()) <= 6 and not re.search(r"[.!?;]", k):
                box.rows.append(("kv", k, v.strip()))
                continue
        box.rows.append(("msg", line))
    return box


# ---- EPUB / print markup ----------------------------------------------------------------
def aria_label(box: Box) -> str:
    if box.title and box.title.lower() != box.label.lower():
        return f"{box.label}: {box.title}"
    return box.label


def to_epub_html(box: Box) -> str:
    cls = f"sbx sbx-{box.kind}" + (f" sbx-s-{box.style}" if box.style else "")
    out = [f'<div class="{cls}" role="group" aria-label="{_attr(aria_label(box))}">']
    if box.title:
        out.append(f'<p class="sbx-title">{_esc(box.title)}</p>')
    items: list[str] = []

    def flush():
        if items:
            out.append('<ul class="sbx-list">' + "".join(f"<li>{i}</li>" for i in items) + "</ul>")
            items.clear()

    for r in box.rows:
        if r[0] == "li":
            items.append(_esc(r[1]))
            continue
        flush()
        if r[0] == "kv":
            out.append(f'<p class="sbx-row"><span class="sbx-k">{_esc(r[1])}:</span> <span class="sbx-v">{_esc(r[2])}</span></p>')
        elif r[0] == "msg":
            out.append(f'<p class="sbx-msg">{_esc(r[1])}</p>')
        else:
            out.append('<hr class="sbx-rule"/>')
    flush()
    out.append("</div>")
    return "".join(out)


_DIV = re.compile(r'<div class="sbx sbx-(?P<kind>[a-z]+)(?: sbx-s-(?P<style>[a-z]+))?"[^>]*>(?P<inner>.*?)</div>', re.S)


def _unesc(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s))


def from_epub_html(m: re.Match) -> Box:
    kind = m.group("kind") if m.group("kind") in KINDS else "system"
    box = Box(kind=kind, style=m.group("style") or "")
    inner = m.group("inner")
    for tag in re.finditer(r'<p class="sbx-title">(.*?)</p>|<p class="sbx-row"><span class="sbx-k">(.*?)</span> <span class="sbx-v">(.*?)</span></p>'
                           r'|<p class="sbx-msg">(.*?)</p>|<li>(.*?)</li>|(<hr class="sbx-rule"/>)', inner, re.S):
        title, k, v, msg, li, rule = tag.groups()
        if title is not None:
            box.title = _unesc(title)
        elif k is not None:
            box.rows.append(("kv", _unesc(k).rstrip(":"), _unesc(v)))
        elif msg is not None:
            box.rows.append(("msg", _unesc(msg)))
        elif li is not None:
            box.rows.append(("li", _unesc(li)))
        elif rule:
            box.rows.append(("rule",))
    return box


def transform_boxes(body_html: str, fn) -> str:
    """Replace every box in a chapter body (as made by to_epub_html) with fn(Box)."""
    return _DIV.sub(lambda m: fn(from_epub_html(m)), body_html)


def has_boxes(body_html: str) -> bool:
    return 'class="sbx sbx-' in body_html


# ---- Royal Road ----------------------------------------------------------------------------
def to_royalroad_html(box: Box, width: int = 80, default_style: str = DEFAULT_STYLE) -> str:
    """A table that keeps its look after Royal Road's cleaner: only background-color, color and
    text-align are used, no classes, no border CSS (Royal Road draws its own border)."""
    k = KINDS[box.kind]
    style = box.style or default_style
    cell = f"background-color:{k['bg']};color:{k['fg']}"
    bar = f"background-color:{k['bar']};color:{k['fg']}"
    mono = style == "console"

    def txt(s: str) -> str:
        s = _esc(s)
        return f"<code>{s}</code>" if mono else s

    rows = []
    if box.title:
        rows.append(f'<tr><td colspan="2" style="{bar};text-align:center"><strong>{txt(box.title)}</strong></td></tr>')
    for r in box.rows:
        if r[0] == "kv":
            rows.append(f'<tr><td style="{cell};text-align:left"><strong>{txt(r[1])}</strong></td>'
                        f'<td style="{cell};text-align:right">{txt(r[2])}</td></tr>')
        elif r[0] == "msg":
            rows.append(f'<tr><td colspan="2" style="{cell};text-align:center">{txt(r[1])}</td></tr>')
        elif r[0] == "li":
            rows.append(f'<tr><td colspan="2" style="{cell};text-align:left">&bull; {txt(r[1])}</td></tr>')
        else:
            rows.append(f'<tr><td colspan="2" style="{bar}"><hr></td></tr>')
    if not rows:
        rows.append(f'<tr><td colspan="2" style="{cell}">&nbsp;</td></tr>')
    return f'<table style="width:{int(width)}%"><tbody>' + "".join(rows) + "</tbody></table>"


# ---- other HTML sites (block quote) -----------------------------------------------------------
def to_quote_html(box: Box) -> str:
    lines = []
    if box.title:
        lines.append(f"<strong>[ {_esc(box.title)} ]</strong>")
    for r in box.rows:
        if r[0] == "kv":
            lines.append(f"<strong>{_esc(r[1])}:</strong> {_esc(r[2])}")
        elif r[0] == "msg":
            lines.append(_esc(r[1]))
        elif r[0] == "li":
            lines.append(f"&bull; {_esc(r[1])}")
        else:
            lines.append("&mdash;&mdash;&mdash;&mdash;")
    return "<blockquote><p>" + "<br>".join(lines) + "</p></blockquote>"


# ---- plain text ------------------------------------------------------------------------------------
def to_text(box: Box) -> str:
    lines = []
    if box.title:
        lines.append(f"[ {box.title} ]")
    for r in box.rows:
        if r[0] == "kv":
            lines.append(f"{r[1]}: {r[2]}")
        elif r[0] == "msg":
            lines.append(r[1])
        elif r[0] == "li":
            lines.append(f"- {r[1]}")
        else:
            lines.append("----")
    return "\n".join(lines)


def to_text_block(box: Box) -> str:
    """A paragraph element holding the plain-text box (the newlines survive the HTML-to-text step)."""
    return f"<p>{_esc(to_text(box))}</p>"


# ---- CSS for the EPUB ------------------------------------------------------------------------------------
_FRAMES = {
    "box": "border: 0.09em solid currentColor; padding: 0.5em 0.8em; font-family: inherit;",
    "double": "border: 0.24em double currentColor; padding: 0.5em 0.8em; font-family: inherit;",
    "console": "border: 0.09em dashed currentColor; padding: 0.5em 0.8em; font-family: monospace;",
    "plain": "border: 0; border-left: 0.2em solid currentColor; padding: 0.3em 0.2em 0.3em 0.9em; font-family: inherit;",
}


def box_css(default_style: str = DEFAULT_STYLE) -> str:
    """Relative units only; no colours (the reader's own text colour is used), so dark mode just works.
    The book's default look is on every box; a per-box style class overrides it."""
    if default_style not in STYLES:
        default_style = DEFAULT_STYLE
    lines = [
        "/* LitRPG boxes: frame only, text keeps the reader's colour */",
        ".sbx { margin: 1.2em 4%; text-align: left; page-break-inside: avoid; break-inside: avoid; " + _FRAMES[default_style] + " }",
        ".sbx p, .sbx li { text-indent: 0; text-align: left; hyphens: none; -webkit-hyphens: none; }",
        ".sbx p { margin: 0.15em 0; }",
        ".sbx .sbx-title { font-weight: bold; text-align: center; margin: 0.1em 0 0.45em; letter-spacing: 0.04em; }",
        ".sbx-quest .sbx-title, .sbx-levelup .sbx-title { text-transform: uppercase; font-size: 0.95em; }",
        ".sbx .sbx-k { font-weight: bold; }",
        ".sbx .sbx-msg { margin: 0.35em 0; }",
        ".sbx .sbx-list { margin: 0.3em 0 0.3em 1.2em; padding: 0; }",
        ".sbx .sbx-list li { margin: 0.1em 0; }",
        ".sbx hr.sbx-rule { border: 0; border-top: 0.06em solid currentColor; margin: 0.45em 0; height: 0; }",
    ]
    for name, decl in _FRAMES.items():
        lines.append(f".sbx.sbx-s-{name} {{ {decl} }}")
    return "\n".join(lines) + "\n"
