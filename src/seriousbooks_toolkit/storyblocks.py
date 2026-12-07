"""Story blocks: text messages, letters and notes, signs and inscriptions.

You write one simple block in a chapter (Markdown or plain text)::

    ```chat Mira and Dray
    Mira: Are you at the harbor?
    Dray: Always. Bring tea.
    [9:41 pm]
    Mira: On my way.
    ```

    ```letter
    Dear Hobb,

    The lamp is out. I have asked the gull, who has opinions.

    -- Wren
    ```

    ```sign Keeper's Rules
    NO LANTERNS PAST THE SECOND STEP
    ---
    By order of the Harbor Board
    ```

The same description is drawn five ways:

* EPUB (and the paperback PDF): outlines only, no colours of its own, so it works on e-ink,
  on a sepia page and in a dark-mode reader. Each message names its sender, so a screen reader
  does not depend on which side a bubble is on.
* Royal Road: a small table with its own colours (it keeps inline colours, removes classes).
* Other HTML sites (AO3, Substack, Patreon): a plain block quote.
* Plain text (Scribble Hub, Wattpad and the rest): simple lines.
* A picture (PNG) for social posts, see png.py.

Nothing here reads a network or a key.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field

# the word after the fence -> (kind, label)
WORDS: dict[str, tuple[str, str]] = {
    "chat": ("chat", "Text messages"), "sms": ("chat", "Text messages"), "texts": ("chat", "Text messages"),
    "dm": ("chat", "Messages"), "messenger": ("chat", "Messages"), "phone": ("chat", "Text messages"),
    "letter": ("letter", "Letter"), "text": ("letter", "Letter"), "note": ("letter", "Note"),
    "memo": ("letter", "Memo"), "mail": ("letter", "Letter"), "email": ("letter", "Email"),
    "sign": ("sign", "Sign"), "inscription": ("sign", "Inscription"), "plaque": ("sign", "Plaque"),
    "banner": ("sign", "Banner"), "engraving": ("sign", "Engraving"),
}
KIND_LABEL = {"chat": "Text messages", "letter": "Letter", "sign": "Sign"}

# Royal Road colours: (background, text) for the table cells
RR = {
    "left": ("#2f3b4a", "#e6ebf2"), "right": ("#1f5a3d", "#e8f6ee"), "note": ("#3a3d42", "#e3e5e8"),
    "bar": ("#202833", "#e6ebf2"), "sign": ("#4a3b2a", "#f3e8d4"),
}

_SENDER_MAX = 30


@dataclass
class Story:
    kind: str = "chat"
    label: str = ""
    title: str = ""
    style: str = ""                  # frame style for signs ("" = the book's default)
    me: str = ""                     # chat: this sender's bubbles sit on the right
    rows: list = field(default_factory=list)
    # chat:   ("msg", sender, text, time, side) ("note", text)
    # letter: ("p", text) ("signed", text)
    # sign:   ("line", text) ("head", text) ("rule",)

    def __post_init__(self):
        if not self.label:
            self.label = KIND_LABEL.get(self.kind, "Block")


def kind_of(word: str) -> str | None:
    w = WORDS.get((word or "").strip().lower())
    return w[0] if w else None


def _esc(s: str) -> str:
    return html.escape(s, quote=False)


def _attr(s: str) -> str:
    return html.escape(s, quote=True)


# ---- parsing --------------------------------------------------------------------------------------------------
_SENDER = re.compile(r"^([^\s:\[(][^:\n]{0,%d}?)\s*(?:\(([^)\n]{1,24})\))?\s*:\s+(\S.*)$" % _SENDER_MAX)


def _split_info(info: str) -> tuple[str, str, str]:
    """title words, style=NAME, me=NAME from the rest of the fence line."""
    style = me = ""
    words = []
    toks = (info or "").split()
    i = 0
    while i < len(toks):
        tok = toks[i]
        m = re.match(r"(?i)^style=([A-Za-z0-9_-]+)$", tok)
        if m:
            style = m.group(1)
        elif re.match(r"(?i)^me=", tok):
            me = tok[3:].strip("\"'")
            while me.startswith('"') or (tok.count('"') == 1 and i + 1 < len(toks)):   # me="Mira Vance"
                i += 1
                if i >= len(toks):
                    break
                tok = toks[i]
                me += " " + tok.strip("\"'")
                if tok.endswith('"'):
                    break
        else:
            words.append(tok)
        i += 1
    return " ".join(words).strip(), style, me.strip()


def parse_story(word: str, info: str, body: str) -> Story:
    kind, label = WORDS.get((word or "").strip().lower(), ("letter", "Letter"))
    title, style, me = _split_info(info)
    s = Story(kind=kind, label=label, title=title, style=style, me=me)
    text = (body or "").strip("\n")
    if kind == "chat":
        _parse_chat(s, text)
    elif kind == "letter":
        _parse_letter(s, text)
    else:
        _parse_sign(s, text)
    return s


def _parse_chat(s: Story, text: str) -> None:
    order: list[str] = []
    last = ""
    pending: list[list] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if re.match(r"^[\[(].{1,60}[\])]$", line):                       # [9:41 pm] / (two hours later)
            s.rows.append(("note", line[1:-1].strip()))
            continue
        m = _SENDER.match(line)
        if m and not re.search(r"[.!?;,]$", m.group(1)) and len(m.group(1).split()) <= 3:
            who, when, msg = m.group(1).strip(), (m.group(2) or "").strip(), m.group(3).strip()
            last = who
            if who not in order:
                order.append(who)
        elif last:
            who, when, msg = last, "", line
        else:
            s.rows.append(("note", line))
            continue
        row = ["msg", who, msg, when, ""]
        s.rows.append(row)
        pending.append(row)
    for row in pending:
        row[4] = _side(row[1], order, s.me)
    s.rows = [tuple(r) if isinstance(r, list) else r for r in s.rows]


def _side(who: str, order: list[str], me: str) -> str:
    if me:
        return "right" if who.lower() == me.lower() else "left"
    return "right" if len(order) > 1 and who == order[1] else "left"


_SIG = re.compile(r"^(--|\u2014|\u2013|~)\s*(\S.*)$", re.S)


def _parse_letter(s: Story, text: str) -> None:
    paras = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    sig = ""
    if len(paras) > 1 and _SIG.match(paras[-1]):
        sig = _SIG.match(paras.pop()).group(2)
    s.rows = [("p", " ".join(p.splitlines())) for p in paras]
    if sig:
        s.rows.append(("signed", " ".join(sig.splitlines())))


def _parse_sign(s: Story, text: str) -> None:
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if re.match(r"^(-{3,}|_{3,}|={3,})$", line):
            s.rows.append(("rule",))
        elif re.match(r"^#+\s*\S", line):
            s.rows.append(("head", re.sub(r"^#+\s*", "", line)))
        else:
            s.rows.append(("line", line))


# ---- EPUB / print markup --------------------------------------------------------------------------------------
def aria_label(s: Story) -> str:
    if s.title and s.kind != "letter":
        return f"{s.label}: {s.title}"
    return s.label


def to_epub_html(s: Story) -> str:
    if s.kind == "letter":
        cls = "letter" + (" sbs-note" if s.label in ("Note", "Memo") else "")
        out = [f'<div class="{cls}" role="group" aria-label="{_attr(s.label)}">']
        if s.title:
            out.append(f'<p class="sbs-date">{_esc(s.title)}</p>')
        for r in s.rows:
            out.append(f'<p class="sbs-signed">{_esc(r[1])}</p>' if r[0] == "signed" else f"<p>{_esc(r[1])}</p>")
        out.append("</div>")
        return "".join(out)
    sty = f" sbs-s-{s.style}" if (s.style and s.kind == "sign") else ""
    out = [f'<div class="sbs sbs-{s.kind}{sty}" role="group" aria-label="{_attr(aria_label(s))}">']
    if s.title and s.kind == "chat":
        out.append(f'<p class="sbs-title">{_esc(s.title)}</p>')
    for r in s.rows:
        if s.kind == "chat":
            if r[0] == "note":
                out.append(f'<p class="sbs-note">{_esc(r[1])}</p>')
            else:
                t = f' <span class="sbs-time">{_esc(r[3])}</span>' if r[3] else ""
                out.append(f'<p class="sbs-bubble sbs-{"r" if r[4] == "right" else "l"}"><span class="sbs-who">{_esc(r[1])}:</span> '
                           f'<span class="sbs-txt">{_esc(r[2])}</span>{t}</p>')
        else:
            if r[0] == "rule":
                out.append('<hr class="sbs-rule"/>')
            elif r[0] == "head":
                out.append(f'<p class="sbs-head">{_esc(r[1])}</p>')
            else:
                out.append(f'<p class="sbs-line">{_esc(r[1])}</p>')
    if s.kind == "sign" and s.title:
        out.insert(1, f'<p class="sbs-head">{_esc(s.title)}</p>')
    out.append("</div>")
    return "".join(out)


_DIV = re.compile(r'<div class="(?P<cls>(?:letter(?: sbs-note)?)|(?:sbs sbs-(?:chat|sign)(?: sbs-s-[A-Za-z0-9_-]+)?))"'
                  r'(?: role="group" aria-label="(?P<label>[^"]*)")?[^>]*>(?P<inner>.*?)</div>', re.S)


def _unesc(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s))


def from_epub_html(m: re.Match) -> Story:
    cls = m.group("cls")
    label = html.unescape(m.group("label") or "")
    inner = m.group("inner")
    if cls.startswith("letter"):
        s = Story(kind="letter", label=label.split(":")[0] or "Letter")
        for tag in re.finditer(r'<p class="(sbs-date|sbs-signed)">(.*?)</p>|<p>(.*?)</p>', inner, re.S):
            k, v, plain = tag.groups()
            if k == "sbs-date":
                s.title = _unesc(v)
            elif k == "sbs-signed":
                s.rows.append(("signed", _unesc(v)))
            else:
                s.rows.append(("p", _unesc(plain)))
        return s
    kind = "chat" if "sbs-chat" in cls else "sign"
    sm = re.search(r"sbs-s-([A-Za-z0-9_-]+)", cls)
    s = Story(kind=kind, style=sm.group(1) if sm else "")
    if label:
        head, _, tail = label.partition(": ")
        s.label = head
        s.title = tail if kind == "chat" else ""
    for tag in re.finditer(r'<p class="(sbs-title|sbs-note|sbs-head|sbs-line)">(.*?)</p>'
                           r'|<p class="sbs-bubble sbs-(l|r)"><span class="sbs-who">(.*?):</span> <span class="sbs-txt">(.*?)</span>(?: <span class="sbs-time">(.*?)</span>)?</p>'
                           r'|(<hr class="sbs-rule"/>)', inner, re.S):
        k, v, side, who, msg, when, rule = tag.groups()
        if k == "sbs-title":
            s.title = _unesc(v)
        elif k == "sbs-note":
            s.rows.append(("note", _unesc(v)))
        elif k == "sbs-head":
            if kind == "sign" and not s.rows and not s.title:
                s.title = _unesc(v)
            else:
                s.rows.append(("head", _unesc(v)))
        elif k == "sbs-line":
            s.rows.append(("line", _unesc(v)))
        elif side:
            s.rows.append(("msg", _unesc(who), _unesc(msg), _unesc(when or ""), "right" if side == "r" else "left"))
        elif rule:
            s.rows.append(("rule",))
    return s


def transform_stories(body_html: str, fn) -> str:
    """Replace every story block in a chapter body (as made by to_epub_html) with fn(Story)."""
    return _DIV.sub(lambda m: fn(from_epub_html(m)), body_html)


def has_stories(body_html: str) -> bool:
    return bool(_DIV.search(body_html))


# ---- Royal Road --------------------------------------------------------------------------------------------------
def to_royalroad_html(s: Story, width: int = 80, styles: dict | None = None) -> str:
    """Tables keep their look after Royal Road's cleaner (inline background-color, color, text-align only)."""
    c = dict(RR)
    if s.kind == "sign" and styles and styles.get(s.style, {}).get("bg"):      # a saved look recolours the sign
        from .statbox import style_colors
        bg, _bar, fg = style_colors(None, styles[s.style])
        c["sign"] = (bg, fg)

    def cell(kind: str, align: str, inner: str, extra: str = "") -> str:
        bg, fg = c[kind]
        return f'<tr><td style="background-color:{bg};color:{fg};text-align:{align}{extra}">{inner}</td></tr>'

    rows: list[str] = []
    if s.kind == "chat":
        if s.title:
            rows.append(cell("bar", "center", f"<strong>{_esc(s.title)}</strong>"))
        for r in s.rows:
            if r[0] == "note":
                rows.append(cell("note", "center", f"<em>{_esc(r[1])}</em>"))
            else:
                t = f" <em>({_esc(r[3])})</em>" if r[3] else ""
                side = "right" if r[4] == "right" else "left"
                rows.append(cell(side, side, f"<strong>{_esc(r[1])}</strong>{t}<br>{_esc(r[2])}"))
        w = width
    elif s.kind == "letter":
        inner = ""
        if s.title:
            inner += f'<p style="text-align:right"><em>{_esc(s.title)}</em></p>'
        for r in s.rows:
            inner += f'<p style="text-align:right">&mdash; {_esc(r[1])}</p>' if r[0] == "signed" else f"<p><em>{_esc(r[1])}</em></p>"
        return f"<blockquote>{inner}</blockquote>"
    else:
        parts: list[str] = []
        items = ([("head", s.title)] if s.title else []) + list(s.rows)
        for r in items:
            if r[0] == "rule":
                parts.append("<hr>")
            else:
                if parts and parts[-1] != "<hr>":
                    parts.append("<br>")
                parts.append(f"<strong>{_esc(r[1])}</strong>")
        rows.append(cell("sign", "center", "".join(parts)))
        w = min(width, 60)
    if not rows:
        rows.append(cell("note", "center", "&nbsp;"))
    return f'<table style="width:{int(w)}%"><tbody>' + "".join(rows) + "</tbody></table>"


# ---- other HTML sites ----------------------------------------------------------------------------------------------
def to_quote_html(s: Story) -> str:
    if s.kind == "letter":
        paras = ([f"<p><em>{_esc(s.title)}</em></p>"] if s.title else [])
        paras += [f"<p>&mdash; {_esc(r[1])}</p>" if r[0] == "signed" else f"<p><em>{_esc(r[1])}</em></p>" for r in s.rows]
        return "<blockquote>" + "".join(paras) + "</blockquote>"
    lines = []
    if s.title:
        lines.append(f"<strong>[ {_esc(s.title)} ]</strong>")
    for r in s.rows:
        if s.kind == "chat":
            lines.append(f"<em>{_esc(r[1])}</em>" if r[0] == "note" else
                         f"<strong>{_esc(r[1])}:</strong> {_esc(r[2])}" + (f" <em>({_esc(r[3])})</em>" if r[3] else ""))
        else:
            lines.append("&mdash;&mdash;&mdash;&mdash;" if r[0] == "rule" else f"<strong>{_esc(r[1])}</strong>")
    return "<blockquote><p>" + "<br>".join(lines) + "</p></blockquote>"


# ---- plain text -----------------------------------------------------------------------------------------------------
def to_text(s: Story) -> str:
    if s.kind == "letter":
        ps = ([s.title] if s.title else []) + [("    -- " + r[1]) if r[0] == "signed" else "    " + r[1] for r in s.rows]
        return "\n\n".join(ps)
    lines = [f"[ {s.title or s.label} ]"]
    for r in s.rows:
        if s.kind == "chat":
            lines.append(f"({r[1]})" if r[0] == "note" else f"{r[1]}: {r[2]}" + (f" ({r[3]})" if r[3] else ""))
        else:
            lines.append("----" if r[0] == "rule" else r[1])
    return "\n".join(lines)


def to_text_block(s: Story) -> str:
    if s.kind == "letter":
        return "".join(f"<p>{_esc(p)}</p>" for p in to_text(s).split("\n\n"))
    return f"<p>{_esc(to_text(s))}</p>"


# ---- CSS for the EPUB ---------------------------------------------------------------------------------------------------
_SIGN_FRAMES = {
    "box": "border: 0.09em solid currentColor;",
    "double": "border: 0.24em double currentColor;",
    "console": "border: 0.09em dashed currentColor;",
    "plain": "border: 0; border-top: 0.09em solid currentColor; border-bottom: 0.09em solid currentColor;",
}


def story_css(default_style: str = "double", styles: dict | None = None) -> str:
    """Relative units only; no colours (the reader's own text colour is used), so dark mode just works."""
    if default_style not in _SIGN_FRAMES:
        default_style = "double"
    lines = [
        "/* story blocks: text messages, letters, signs. Outlines only, text keeps the reader's colour */",
        ".sbs { margin: 1.2em 4%; text-align: left; page-break-inside: avoid; break-inside: avoid; }",
        ".sbs p { text-indent: 0; text-align: left; hyphens: none; -webkit-hyphens: none; margin: 0.25em 0; }",
        ".sbs .sbs-title { text-align: center; font-weight: bold; font-size: 0.9em; letter-spacing: 0.04em; margin: 0 0 0.6em; }",
        ".sbs-bubble { border: 0.09em solid currentColor; border-radius: 0.8em; padding: 0.3em 0.7em; margin-top: 0.4em; margin-bottom: 0.4em; }",
        ".sbs-bubble.sbs-l { margin-right: 22%; margin-left: 0; }",
        ".sbs-bubble.sbs-r { margin-left: 22%; margin-right: 0; border-style: double; border-width: 0.2em; }",
        ".sbs-who { font-weight: bold; font-size: 0.85em; letter-spacing: 0.03em; }",
        ".sbs-time { font-style: italic; font-size: 0.75em; }",
        ".sbs .sbs-note { text-align: center; font-style: italic; font-size: 0.85em; margin: 0.6em 0; }",
        ".letter { margin: 1.2em 8%; padding: 0.4em 0 0.4em 0.8em; border-left: 0.12em solid currentColor; }",
        ".letter p { text-indent: 0; margin: 0 0 0.6em; font-style: italic; }",
        ".letter .sbs-date { text-align: right; font-style: normal; font-size: 0.9em; }",
        ".letter .sbs-signed { text-align: right; font-style: normal; margin-top: 0.8em; }",
        ".letter .sbs-signed::before { content: \"\\2014\\00a0\"; }",
        ".sbs-sign { margin: 1.4em 10%; padding: 0.8em 1em; text-align: center; " + _SIGN_FRAMES[default_style] + " }",
        ".sbs-sign p { text-align: center; font-weight: bold; letter-spacing: 0.08em; margin: 0.2em 0; }",
        ".sbs-sign p.sbs-head { font-size: 1.1em; margin-bottom: 0.5em; }",
        ".sbs-sign hr.sbs-rule { border: 0; border-top: 0.06em solid currentColor; margin: 0.5em 20%; height: 0; }",
    ]
    for name, decl in _SIGN_FRAMES.items():
        lines.append(f".sbs-sign.sbs-s-{name} {{ {decl} }}")
    from .statbox import frame_of
    for name in (styles or {}):
        lines.append(f".sbs-sign.sbs-s-{name} {{ {_SIGN_FRAMES[frame_of(name, styles, 'double')]} }}")
    return "\n".join(lines) + "\n"
