"""A Royal Road preview: roughly what a chapter looks like after Royal Road's cleaner, in its light
and dark themes and at phone width, plus a list of things Royal Road would remove or change.

This is an approximation built from Royal Road's own guides and what authors report on the forums
(its editor keeps a short list of tags and inline style properties and removes classes, ids,
stylesheets and most border CSS; it draws its own table border). Royal Road can change this at any time,
so use the site's own Preview before you publish. Nothing is sent anywhere.
"""
from __future__ import annotations

import html
import re
from html.parser import HTMLParser

ALLOWED_TAGS = {
    "p", "br", "strong", "b", "em", "i", "u", "s", "strike", "del", "sub", "sup", "blockquote", "hr",
    "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "table", "thead", "tbody", "tfoot", "tr", "td", "th",
    "caption", "a", "img", "span", "div", "pre", "code",
}
DROP_WITH_CONTENT = {"script", "style", "iframe", "object", "embed", "form", "input", "button", "textarea", "select",
                     "link", "meta", "head", "title", "noscript", "svg", "video", "audio", "canvas"}
VOID = {"br", "hr", "img"}
ALLOWED_ATTRS = {
    "*": {"style"},
    "a": {"href", "title"},
    "img": {"src", "alt", "width", "height", "title"},
    "td": {"colspan", "rowspan", "align", "valign", "width", "height"},
    "th": {"colspan", "rowspan", "align", "valign", "width", "height"},
    "table": {"width", "cellpadding", "cellspacing", "border", "align"},
    "tr": {"align", "valign"},
}
# inline CSS properties Royal Road keeps (kept short on purpose; see the module note)
ALLOWED_CSS = {"color", "background-color", "text-align", "vertical-align", "font-weight", "font-style",
               "text-decoration", "width", "height", "font-size"}
UNSURE_CSS = {"font-size", "height"}      # kept here, but Royal Road may change them
BORDER_CSS = re.compile(r"^(border|outline)(-|$)")
# properties Royal Road is known to remove (its developers say styles are allowed one by one); anything else
# that is not on ALLOWED_CSS is removed in this preview too, but only flagged as "may be removed"
KNOWN_STRIPPED = {"box-shadow", "text-shadow", "transition", "animation", "position", "display", "float", "z-index",
                  "content", "cursor", "overflow", "transform", "filter", "opacity", "top", "left", "right", "bottom"}
_NAMED = {"white": (255, 255, 255), "black": (0, 0, 0), "red": (255, 0, 0), "green": (0, 128, 0), "blue": (0, 0, 255),
          "yellow": (255, 255, 0), "gray": (128, 128, 128), "grey": (128, 128, 128), "orange": (255, 165, 0),
          "purple": (128, 0, 128), "navy": (0, 0, 128), "silver": (192, 192, 192), "lime": (0, 255, 0), "teal": (0, 128, 128)}


def parse_color(v: str):
    v = (v or "").strip().lower().replace("!important", "").strip()
    if v in _NAMED:
        return _NAMED[v]
    m = re.fullmatch(r"#([0-9a-f]{3})", v)
    if m:
        return tuple(int(c * 2, 16) for c in m.group(1))
    m = re.fullmatch(r"#([0-9a-f]{6})", v)
    if m:
        return tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))
    m = re.fullmatch(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*[\d.]+\s*)?\)", v)
    if m:
        return tuple(min(255, int(x)) for x in m.groups())
    return None


def luminance(rgb) -> float:
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def parse_style(style: str) -> list[tuple[str, str]]:
    out = []
    for part in (style or "").split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            if k.strip():
                out.append((k.strip().lower(), v.strip()))
    return out


class _Cleaner(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.out: list[str] = []
        self.flags: list[dict] = []
        self.skip = 0            # depth inside a dropped-with-content tag
        self.skip_tag = ""
        self._seen: set[tuple] = set()

    def flag(self, level: str, text: str, key=None):
        k = key or (level, text)
        if k in self._seen:
            for f in self.flags:
                if f.get("key") == k:
                    f["count"] += 1
            return
        self._seen.add(k)
        self.flags.append({"level": level, "text": text, "count": 1, "key": k})

    # ---- parser callbacks
    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if self.skip:
            if tag == self.skip_tag:
                self.skip += 1
            return
        if tag in DROP_WITH_CONTENT:
            if tag in VOID or tag in ("input", "link", "meta"):
                self.flag("removed", f"<{tag}> is removed by Royal Road.", ("tag", tag))
                return
            self.skip, self.skip_tag = 1, tag
            self.flag("removed", f"<{tag}> and everything inside it is removed by Royal Road.", ("tag", tag))
            return
        if tag not in ALLOWED_TAGS:
            self.flag("removed", f"<{tag}> is not kept; its text is kept without the tag.", ("tag", tag))
            return
        kept = []
        for name, val in attrs:
            name = name.lower()
            val = val or ""
            allowed = ALLOWED_ATTRS.get("*", set()) | ALLOWED_ATTRS.get(tag, set())
            if name in ("class", "id"):
                self.flag("removed", f"The {name} attribute is removed (Royal Road has no classes or ids of your own), so styling that depends on it is lost.", ("attr", name))
                continue
            if name.startswith("on"):
                self.flag("removed", f"Script attribute {name} is removed.", ("attr", name))
                continue
            if name == "href" and tag == "a" and re.match(r"^\s*(javascript|data):", val, re.I):
                self.flag("removed", "A link that runs script was removed.", ("attr", "js-href"))
                continue
            if name not in allowed:
                if not name.startswith(("aria-", "data-", "role", "epub:")):
                    self.flag("removed", f"The {name} attribute on <{tag}> is removed.", ("attr", name, tag))
                continue
            if name == "style":
                val = self._clean_style(val, tag)
                if not val:
                    continue
            if name == "border" and tag == "table":
                self.flag("changed", "Royal Road draws its own table border; a border you set is overridden.", ("border",))
            kept.append((name, val))
        attr = "".join(f' {n}="{html.escape(v, quote=True)}"' for n, v in kept)
        self._contrast(tag, kept)
        self.out.append(f"<{tag}{attr}>")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag.lower() not in VOID and tag.lower() in ALLOWED_TAGS and not self.skip:
            self.out.append(f"</{tag.lower()}>")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if self.skip:
            if tag == self.skip_tag:
                self.skip -= 1
            return
        if tag in ALLOWED_TAGS and tag not in VOID:
            self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)

    def handle_entityref(self, name):
        if not self.skip:
            self.out.append(f"&{name};")

    def handle_charref(self, name):
        if not self.skip:
            self.out.append(f"&#{name};")

    # ---- style
    def _clean_style(self, style: str, tag: str) -> str:
        kept = []
        for k, v in parse_style(style):
            if k in ALLOWED_CSS:
                kept.append(f"{k}:{v}")
                if k in UNSURE_CSS:
                    self.flag("warn", f"{k} is kept in this preview, but Royal Road may change or ignore it.", ("unsure", k))
                if k == "width" and re.search(r"\d{3,}px", v):
                    px = int(re.search(r"(\d{3,})px", v).group(1))
                    if px > 400:
                        self.flag("warn", f"A fixed width of {px}px is wider than most phone screens; use a percentage.", ("wide", px))
            elif BORDER_CSS.match(k):
                self.flag("removed", "Border CSS is removed (Royal Road draws its own table border).", ("css", "border"))
            elif k in KNOWN_STRIPPED:
                self.flag("removed", f"The CSS property {k} is removed.", ("css", k))
            else:
                self.flag("warn", f"{k} is not one of the style settings known to survive on Royal Road. This preview removes it, and the real site may too.", ("css", k))
        return ";".join(kept)

    def _contrast(self, tag: str, attrs):
        st = dict(parse_style(dict(attrs).get("style", "")))
        fg, bg = parse_color(st.get("color", "")), parse_color(st.get("background-color", ""))
        if fg is not None and bg is not None:
            ratio = contrast(fg, bg)
            if ratio < 4.5:
                self.flag("warn", f"Text colour {st['color']} on {st['background-color']} is hard to read (contrast {ratio:.1f}:1; aim for 4.5 or more).",
                          ("contrast", st["color"], st["background-color"]))
        if fg is not None and tuple(fg) in ((255, 255, 255), (0, 0, 0)):
            self.flag("warn", "Pure white or pure black text colours are swapped by Royal Road's themes. Use a soft off-white or dark grey.", ("pure",))
        elif fg is not None and bg is None and tag not in ("a",):
            lum = luminance(fg)
            if lum < 0.08 or lum > 0.85:
                self.flag("warn", f"Text colour {st['color']} has no background colour with it, so it may be unreadable in one of the two themes. Add a background colour too.", ("nobg", st["color"]))


def sanitize(html_in: str) -> tuple[str, list[dict]]:
    """(cleaned HTML, flags). Each flag is {level: removed|changed|warn, text, count}."""
    c = _Cleaner()
    c.feed(html_in)
    c.close()
    flags = [{k: v for k, v in f.items() if k != "key"} for f in c.flags]
    order = {"removed": 0, "changed": 1, "warn": 2}
    flags.sort(key=lambda f: order.get(f["level"], 9))
    return "".join(c.out), flags


# ---- the preview page -----------------------------------------------------------------------------
_THEMES = {
    "light": {"page": "#e9ecef", "card": "#ffffff", "text": "#333333", "muted": "#6c757d", "line": "#a0a4a8", "cell": "#e8edf4", "note": "#f1f3f5"},
    "dark": {"page": "#121212", "card": "#1e1e1e", "text": "#d4d4d4", "muted": "#9aa0a6", "line": "#6b6f73", "cell": "#2c3a4f", "note": "#262626"},
}


def _swap_pure(html_in: str, theme: str) -> str:
    """Royal Road turns pure white text black in the light theme and pure black text white in the dark one."""
    pure_white = r"(?i)(?<![-\w])color\s*:\s*(#fff(?:fff)?|white|rgb\(\s*255\s*,\s*255\s*,\s*255\s*\))"
    pure_black = r"(?i)(?<![-\w])color\s*:\s*(#000(?:000)?|black|rgb\(\s*0\s*,\s*0\s*,\s*0\s*\))"
    if theme == "light":
        return re.sub(pure_white, "color:#212529", html_in)
    return re.sub(pure_black, "color:#f1f1f1", html_in)


def preview_document(clean_html: str, title: str, theme: str = "light", pre: str = "", post: str = "") -> str:
    """A standalone page that imitates Royal Road's chapter page. Responsive, so the same page works at phone width."""
    th = _THEMES.get(theme) or _THEMES["light"]
    body = _swap_pure(clean_html, theme if theme in _THEMES else "light")

    def note(n: str) -> str:
        return f'<div class="note"><strong>Author\'s Note</strong><p>{html.escape(n)}</p></div>' if n else ""

    css = f"""
html,body{{margin:0;padding:0;background:{th['page']};color:{th['text']};}}
body{{font:16px/1.65 "Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;padding:14px;}}
.card{{max-width:760px;margin:0 auto;background:{th['card']};padding:18px 22px 24px;border-radius:4px;}}
h1.t{{font-size:1.5rem;margin:.2em 0 .8em;text-align:center}}
.chapter-inner p{{margin:0 0 1em;}}
.chapter-inner table{{width:100%;border-collapse:separate;border-spacing:2px;margin:0 auto 1em;}}
.chapter-inner td,.chapter-inner th{{border:1px solid {th['line']};padding:3px 8px;background:{th['cell']};vertical-align:middle;}}
.chapter-inner blockquote{{margin:1em 0;padding:.4em 1em;border-left:4px solid {th['line']};}}
.chapter-inner hr{{border:0;border-top:1px solid {th['line']};margin:.4em 0;}}
.chapter-inner img{{max-width:100%;height:auto;}}
.chapter-inner code{{font-family:Consolas,Menlo,monospace;font-size:.95em;}}
.note{{background:{th['note']};border:1px solid {th['line']};padding:.6em 1em;margin:0 0 1.2em;border-radius:3px;font-size:.95rem;}}
.note p{{margin:.3em 0 0}}
.badge{{font-size:.75rem;color:{th['muted']};text-align:center;margin:0 0 .6em}}
"""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><style>{css}</style></head>'
            f'<body><div class="card"><p class="badge">Preview: approximate Royal Road {theme} theme</p>'
            f'<h1 class="t">{html.escape(title)}</h1>{note(pre)}<div class="chapter-inner">{body}</div>{note(post)}</div></body></html>')
