"""Print-ready paperback interior PDF for KDP (ReportLab, fonts embedded).

Same sections and order as the EPUB (Builder pages). Margins/gutter follow KDP's page-count table.
Page count of the result feeds the paperback cover spine width.
"""
from __future__ import annotations

import io
from pathlib import Path
from xml.sax.saxutils import escape

from lxml import etree
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Flowable, Frame, Image, PageBreak, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle, KeepTogether)
from reportlab.platypus.tableofcontents import TableOfContents

from .build import Builder
from .config import Book, ConfigError
from .cover import parse_trim

GUTTER = [(150, 0.375), (300, 0.5), (500, 0.625), (700, 0.75), (828, 0.875)]   # KDP minimum inside margins
MIN_PAGES = 24
XHTML = "http://www.w3.org/1999/xhtml"
FONT_SETS = [  # regular, bold, italic, bold-italic
    [f"/usr/share/fonts/truetype/liberation/LiberationSerif-{s}.ttf" for s in ("Regular", "Bold", "Italic", "BoldItalic")],
    [f"/usr/share/fonts/truetype/sand-box/google/Crimson Text/CrimsonText-{s}.ttf" for s in ("Regular", "Bold", "Italic", "BoldItalic")],
]


def _flow_height(items: list, width: float) -> float:
    """Total height of flowables at `width` (for CondPageBreak).

    Includes spaceBefore/spaceAfter, which ReportLab applies around each flowable and which
    wrap() alone does not. A small slack covers rounding so a block is not left one line short.
    """
    total, prev_after = 0.0, 0.0
    for i, f in enumerate(items):
        before = f.getSpaceBefore() if hasattr(f, "getSpaceBefore") else 0
        after = f.getSpaceAfter() if hasattr(f, "getSpaceAfter") else 0
        _aw, ah = f.wrap(width, 1e8)
        total += (before if i == 0 else max(prev_after, before)) + ah
        prev_after = after
    return total + prev_after + 2  # 2 pt slack so a tight fit does not overflow by one line


def gutter_for(pages: int) -> float:
    for limit, g in GUTTER:
        if pages <= limit:
            return g
    raise ConfigError("KDP paperbacks max out at 828 pages")


def _reg(name: str, path: str) -> None:
    if name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(name, path))


def _bind_family(prefix: str, paths: list[str]) -> None:
    names = (prefix, f"{prefix}-Bold", f"{prefix}-Italic", f"{prefix}-BoldItalic")
    for name, path in zip(names, paths):
        _reg(name, path)
    pdfmetrics.registerFontFamily(prefix, normal=names[0], bold=names[1], italic=names[2], boldItalic=names[3])


def register_fonts(custom: dict | None = None, typo=None) -> str:
    """Register an embedded TTF family 'Body'. Falls back to the Vera family bundled with ReportLab.

    When typography is on and print.fonts is not set, bundled or configured typography faces are used
    for Body, and Heading/Chapter if those faces differ.
    """
    import reportlab
    from reportlab import rl_config
    from reportlab.lib.styles import ParagraphStyle as _PS

    def _activate(label: str) -> str:
        _PS.defaults["fontName"] = "Body"
        _PS.defaults["bulletFontName"] = "Body"
        rl_config.canvas_basefontname = "Body"
        return label

    if typo and not custom:
        from .typography import print_font_paths
        body, heading, chapter = print_font_paths(typo, "body"), print_font_paths(typo, "heading"), print_font_paths(typo, "chapter")
        _bind_family("Body", body)
        if heading != body:
            _bind_family("Heading", heading)
        if chapter != body and chapter != heading:
            _bind_family("Chapter", chapter)
        return _activate(typo.body.family)

    vera = Path(reportlab.__file__).parent / "fonts"
    cands = []
    if custom:
        cands.append([custom.get(k, "") for k in ("regular", "bold", "italic", "bolditalic")])
    cands += FONT_SETS + [[str(vera / n) for n in ("Vera.ttf", "VeraBd.ttf", "VeraIt.ttf", "VeraBI.ttf")]]
    for c in cands:
        if all(p and Path(p).is_file() for p in c):
            _bind_family("Body", c)
            return _activate(Path(c[0]).stem)
    raise ConfigError("no usable TTF fonts found; set print.fonts: {regular, bold, italic, bolditalic}")


class Blank(Flowable):
    """Fills the rest of a page; used to push the next chapter onto a right-hand page."""
    def __init__(self, only_if_verso=True):
        super().__init__()
        self.only_if_verso = only_if_verso

    blanked = False

    def wrap(self, aw, ah):
        self.blanked = self.canv.getPageNumber() % 2 == 0 or not self.only_if_verso
        return (aw, ah - 1) if self.blanked else (0, 0)

    def draw(self):
        pass


class Heading(Paragraph):
    toc = None


class Doc(BaseDocTemplate):
    def __init__(self, fn, trim, margins, meta, **kw):
        w, h = trim
        super().__init__(fn, pagesize=(w, h), title=meta[0], author=meta[1], initialFontName="Body", initialFontSize=10, **kw)
        self.trim, self.m = trim, margins
        self.body_start = None
        self.skip_head: set[int] = set()
        self.blank_pages: set[int] = set()
        self.pageTemplates = [PageTemplate(id=n, frames=[self._frame(n)], onPageEnd=self._decor) for n in ("recto", "verso")]
        self.book_title, self.book_author = meta

    def _frame(self, side):
        top, bottom, inner, outer = self.m
        w, h = self.trim
        left = inner if side == "recto" else outer
        right = outer if side == "recto" else inner
        return Frame(left, bottom, w - left - right, h - top - bottom, 0, 0, 0, 0, id=side)

    def handle_pageBegin(self):
        want = "recto" if (self.page + 1) % 2 == 1 else "verso"
        self.pageTemplate = next(t for t in self.pageTemplates if t.id == want)
        super().handle_pageBegin()

    def _decor(self, c, doc):
        n = c.getPageNumber()
        if n in self.blank_pages or self.body_start is None or n < self.body_start:
            return
        w, h = self.trim
        c.saveState()
        c.setFont("Body", 9)
        if n not in self.skip_head:
            text = self.book_author if n % 2 == 0 else self.book_title
            c.drawCentredString(w / 2, h - self.m[0] + 0.3 * inch, text.upper())
        c.drawCentredString(w / 2, self.m[1] - 0.35 * inch, str(n - self.body_start + 1))
        c.restoreState()

    def beforeDocument(self):
        self._seen_ch = False

    def afterFlowable(self, f):
        if isinstance(f, Blank) and f.blanked:
            self.blank_pages.add(self.page)
        if isinstance(f, Heading) and f.toc:
            title, is_ch = f.toc
            if is_ch and not self._seen_ch:
                self._seen_ch, self.body_start = True, self.page
            self.skip_head.add(self.page)
            self.notify("TOCEntry", (0, title, self.page - (self.body_start or self.page) + 1))


def _em_pts(value: str, size: float) -> float:
    s = str(value or "").strip().lower()
    if s.endswith("em"):
        return float(s[:-2] or 1) * size
    if s.endswith("rem"):
        return float(s[:-3] or 1) * size
    if s.endswith("%"):
        return float(s[:-1] or 100) / 100 * size
    try:
        return float(s) * size
    except ValueError:
        return 1.2 * size


def _heading_font(typo, role: str, weight: str = "Bold") -> str:
    if not typo:
        return f"Body-{weight}"
    from .typography import print_font_paths
    body = print_font_paths(typo, "body")
    paths = print_font_paths(typo, role)
    prefix = "Body"
    if role == "heading" and paths != body:
        prefix = "Heading"
    if role == "chapter" and paths != body:
        from .typography import print_font_paths as _p
        heading = _p(typo, "heading")
        prefix = "Chapter" if paths != heading else ("Heading" if heading != body else "Body")
    return f"{prefix}-{weight}"


def _styles(size: float, leading: float, typo=None, language: str = "en"):
    align = TA_LEFT if typo and typo.align == "left" else TA_JUSTIFY
    if typo and typo.paragraph == "block":
        indent = 0
    elif typo:
        indent = _em_pts(typo.indent, size)
    else:
        indent = 0.25 * inch
    hyph = None
    if typo and typo.hyphenate:
        hyph = (language or "en").replace("-", "_")
    kw = dict(fontName="Body", fontSize=size, leading=leading, alignment=align, firstLineIndent=indent,
              spaceBefore=0, spaceAfter=0, hyphenationLang=hyph)
    if typo:
        kw["allowWidows"] = 0
        kw["allowOrphans"] = 0
    base = ParagraphStyle("p", **kw)
    st = {"p": base}
    st["p0"] = ParagraphStyle("p0", parent=base, firstLineIndent=0)
    st["sb"] = ParagraphStyle("sb", parent=base, alignment=TA_CENTER, firstLineIndent=0, spaceBefore=leading, spaceAfter=leading)
    st["c"] = ParagraphStyle("c", parent=base, alignment=TA_CENTER, firstLineIndent=0, spaceAfter=leading * 0.6)
    h1font = _heading_font(typo, "chapter")
    h2font = _heading_font(typo, "heading")
    st["title"] = ParagraphStyle("title", parent=st["c"], fontName=h2font, fontSize=size * 2.4, leading=size * 3, spaceAfter=leading)
    st["h1"] = ParagraphStyle("h1", parent=st["c"], fontName=h1font, fontSize=size * 1.7, leading=size * 2.1, spaceAfter=leading * 1.5)
    # Subtle copyright heading: must not look like a chapter title or force a new page
    st["cr_h"] = ParagraphStyle("cr_h", parent=st["c"], fontName=h2font, fontSize=size * 0.85, leading=leading,
                               spaceAfter=leading * 1.2)
    st["h1_front"] = ParagraphStyle("h1_front", parent=st["c"], fontName=h2font, fontSize=size * 1.25, leading=size * 1.6,
                                    spaceBefore=leading, spaceAfter=leading)
    st["h2"] = ParagraphStyle("h2", parent=st["c"], fontName=h2font, fontSize=size * 1.2, leading=size * 1.5, spaceBefore=leading, spaceAfter=leading * .5)
    st["dt"] = ParagraphStyle("dt", parent=base, fontName="Body-Bold", firstLineIndent=0, spaceBefore=leading * .6, alignment=0)
    st["dd"] = ParagraphStyle("dd", parent=base, firstLineIndent=0, leftIndent=0.25 * inch, alignment=0)
    st["small"] = ParagraphStyle("small", parent=st["c"], fontSize=size * 0.85, leading=leading * 0.9)
    st["quote"] = ParagraphStyle("quote", parent=base, fontName="Body-Italic", leftIndent=0.4 * inch, rightIndent=0.4 * inch,
                                 firstLineIndent=0, alignment=0, spaceAfter=leading * .6)
    st["letter"] = ParagraphStyle("letter", parent=st["quote"], fontName="Body-Italic", leftIndent=0.5 * inch, rightIndent=0.5 * inch)
    st["stats"] = ParagraphStyle("stats", parent=base, firstLineIndent=0, alignment=0, spaceBefore=2, spaceAfter=2,
                                 borderWidth=0.5, borderPadding=6, borderColor=None)
    return st


def _local(el):
    return etree.QName(el).localname


def inline(el, plain_links=True) -> str:
    out = escape(el.text or "")
    for ch in el:
        t = _local(ch)
        inner = inline(ch)
        if t in ("strong", "b"):
            out += f"<b>{inner}</b>"
        elif t in ("em", "i"):
            out += f"<i>{inner}</i>"
        elif t == "br":
            out += "<br/>"
        elif t == "a" and ch.get("href", "").startswith("http") and plain_links:
            href = ch.get("href")
            out += inner if inner.strip().rstrip("/") == href.rstrip("/") else f"{inner} ({escape(href)})"
        else:
            out += inner
        out += escape(ch.tail or "")
    return out


class Converter:
    def __init__(self, st, images: dict[str, bytes], width: float, height: float, box_style: str = "box", box_styles: dict | None = None):
        self.st, self.images, self.w, self.h = st, images, width, height
        self.box_style = box_style
        self.box_styles = box_styles or {}

    def convert(self, body: str, skip_h1: bool = False) -> list:
        root = etree.fromstring(f'<div xmlns="{XHTML}" xmlns:epub="http://www.idpf.org/2007/ops">{body}</div>')
        return self.walk(root, False, skip_h1)

    def walk(self, el, centered: bool, skip_h1: bool = False) -> list:
        out, st, first = [], self.st, True
        for ch in el:
            t = _local(ch)
            cls = (ch.get("class") or "")
            center = centered or any(k in cls for k in ("title-page", "copyright", "dedication", "epigraph", "center", "part"))
            if t == "header" or (t in ("section", "div") and "ch-head" in cls):
                for sub in ch:
                    if _local(sub) == "h1":
                        continue
                    out.append(Paragraph(inline(sub), st["c"]))
                first = True
            elif t in ("section", "div"):
                if "fig" in cls:
                    out += self.fig(ch)
                elif "sbx" in cls.split():
                    out.append(self.box(ch, cls))
                    first = True
                elif "sbs" in cls.split():
                    out += self.story(ch, cls)
                    first = True
                elif any(k in cls for k in ("letter", "stats", "sys", "sheet")):
                    style = st["letter"] if "letter" in cls else st["stats"]
                    for sub in ch:
                        sc = sub.get("class") or ""
                        if "sbs-date" in sc or "sbs-signed" in sc:
                            sty = ParagraphStyle("sbs_r", parent=style, alignment=2, spaceBefore=4 if "signed" in sc else 0)
                            txt = ("\u2014 " if "signed" in sc else "") + inline(sub)
                            out.append(Paragraph(txt, sty))
                        else:
                            out.append(Paragraph(inline(sub), style))
                    first = True
                else:
                    out += self.walk(ch, center, skip_h1)
                    first = True
            elif t == "h1":
                if skip_h1:
                    continue  # chapter/part headings are added by the caller so they can carry the TOC entry
                cls_h = (ch.get("class") or "")
                if "book-title" in cls_h:
                    style = st["title"]
                    text = inline(ch)
                elif "copyright-title" in cls_h:
                    style = st["cr_h"]
                    text = inline(ch).upper()
                else:
                    style = st["h1_front"]
                    text = inline(ch)
                out.append(Paragraph(text, style))
                first = True
            elif t == "h2":
                out.append(Paragraph(inline(ch), st["h2"]))
                first = True
            elif t == "p":
                if "sb" in cls:
                    out.append(Paragraph(inline(ch), st["sb"]))
                    first = True
                    continue
                if "book-title" in cls:
                    style = st["title"]
                elif center or "cap" in cls or "attr" in cls:
                    style = st["small"] if ("cap" in cls or "attr" in cls) else st["c"]
                else:
                    style = st["p0"] if (first or "first" in cls or "noindent" in cls) else st["p"]
                if ch.find(f"{{{XHTML}}}img") is not None and not (ch.text or "").strip():
                    out += self.fig(ch)
                else:
                    out.append(Paragraph(inline(ch), style))
                first = False
            elif t == "dl":
                for d in ch:
                    out.append(Paragraph(inline(d), st["dt"] if _local(d) == "dt" else st["dd"]))
            elif t in ("ul", "ol"):
                out += [Paragraph(inline(li), st["c"]) for li in ch]
            elif t == "blockquote":
                out += [Paragraph(inline(p), st["quote"]) for p in ch]
            elif t == "img":
                out += self.fig(ch)
            elif t in ("pre", "table"):
                out.append(Paragraph(escape("".join(ch.itertext()).strip()), st["p0"]))
        return out

    def box(self, el, cls: str):
        """A LitRPG box as a framed table that stays on one page when it can."""
        from reportlab.lib import colors
        from .statbox import frame_of
        style = frame_of(next((c[6:] for c in cls.split() if c.startswith("sbx-s-")), self.box_style), self.box_styles, self.box_style)
        base = self.st["p0"]
        # "console" is a dashed frame in print: the PDF only uses the embedded book fonts (KDP wants every font embedded)
        size = base.fontSize * 0.92
        common = dict(parent=base, fontSize=size, leading=size * 1.3, alignment=0, firstLineIndent=0, spaceAfter=0, spaceBefore=0)
        left = ParagraphStyle("sbx_l", **common)
        right = ParagraphStyle("sbx_r", **{**common, "alignment": 2})
        mid = ParagraphStyle("sbx_c", **{**common, "alignment": 1})
        head = ParagraphStyle("sbx_h", **{**common, "alignment": 1, "fontName": "Body-Bold"})
        rows, spans, rules = [], [], []
        for ch in el:
            t, c = _local(ch), (ch.get("class") or "")
            r = len(rows)
            if t == "p" and "sbx-title" in c:
                rows.append([Paragraph(inline(ch), head), ""])
                spans.append(("SPAN", (0, r), (1, r)))
            elif t == "p" and "sbx-row" in c:
                k = ch.find(f".//{{{XHTML}}}span[@class='sbx-k']")
                v = ch.find(f".//{{{XHTML}}}span[@class='sbx-v']")
                kt = escape("".join(k.itertext())) if k is not None else ""
                rows.append([Paragraph(f"<b>{kt}</b>", left), Paragraph(inline(v) if v is not None else "", right)])
            elif t == "p":
                rows.append([Paragraph(inline(ch), mid), ""])
                spans.append(("SPAN", (0, r), (1, r)))
            elif t == "ul":
                for li in ch:
                    r = len(rows)
                    rows.append([Paragraph("\u2022 " + inline(li), left), ""])
                    spans.append(("SPAN", (0, r), (1, r)))
            elif t == "hr":
                rows.append([Spacer(1, 1), ""])
                spans.append(("SPAN", (0, r), (1, r)))
                rules.append(("LINEBELOW", (0, r), (1, r), 0.5, colors.black))
        if not rows:
            rows = [[Paragraph("&nbsp;", left), ""]]
        total = self.w * 0.9
        pad = 4
        tbl = Table(rows, colWidths=[total * 0.5 - pad, total * 0.5 - pad], hAlign="CENTER")
        cmds = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
                ("LEFTPADDING", (0, 0), (-1, -1), pad), ("RIGHTPADDING", (0, 0), (-1, -1), pad)] + spans + rules
        if style == "plain":
            cmds += [("LINEBEFORE", (0, 0), (0, -1), 1.6, colors.black)]
        elif style == "double":
            cmds += [("BOX", (0, 0), (-1, -1), 0.6, colors.black)]
        else:
            cmds += [("BOX", (0, 0), (-1, -1), 0.8, colors.black, None, (3, 2) if style == "console" else None)]
        tbl.setStyle(TableStyle(cmds))
        if style == "double":
            outer = Table([[tbl]], colWidths=[total - 2 * pad + 4], hAlign="CENTER")
            outer.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1.6, colors.black), ("LEFTPADDING", (0, 0), (-1, -1), 2),
                                       ("RIGHTPADDING", (0, 0), (-1, -1), 2), ("TOPPADDING", (0, 0), (-1, -1), 2),
                                       ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
            tbl = outer
        gap = base.leading * 0.5
        return KeepTogether([Spacer(1, gap), tbl, Spacer(1, gap)])

    def story(self, el, cls: str):
        """Text messages (rounded outlines, sender names) and signs (framed, centred) for the paperback."""
        from reportlab.lib import colors
        base = self.st["p0"]
        size = base.fontSize * 0.92
        common = dict(parent=base, fontSize=size, leading=size * 1.3, firstLineIndent=0, spaceAfter=0, spaceBefore=0)
        gap = base.leading * 0.5
        if "sbs-chat" in cls:
            left = ParagraphStyle("sbs_l", **{**common, "alignment": 0})
            mid = ParagraphStyle("sbs_c", **{**common, "alignment": 1, "fontName": "Body-Italic", "fontSize": size * 0.9})
            head = ParagraphStyle("sbs_h", **{**common, "alignment": 1, "fontName": "Body-Bold"})
            items = []
            for ch in el:
                c = ch.get("class") or ""
                if "sbs-title" in c:
                    items.append(Paragraph(inline(ch), head))
                elif "sbs-note" in c:
                    items.append(Spacer(1, 2))
                    items.append(Paragraph(inline(ch), mid))
                    items.append(Spacer(1, 2))
                elif "sbs-bubble" in c:
                    right = "sbs-r" in c.split()
                    who = ch.find(f".//{{{XHTML}}}span[@class='sbs-who']")
                    txt = ch.find(f".//{{{XHTML}}}span[@class='sbs-txt']")
                    when = ch.find(f".//{{{XHTML}}}span[@class='sbs-time']")
                    label = escape("".join(who.itertext())) if who is not None else ""
                    tail = f" <i>{escape(''.join(when.itertext()))}</i>" if when is not None else ""
                    t = Table([[Paragraph(f"<b>{label}</b> " + (inline(txt) if txt is not None else "") + tail, left)]],
                              colWidths=[self.w * 0.72], hAlign="RIGHT" if right else "LEFT")
                    style = [("BOX", (0, 0), (-1, -1), 1.4 if right else 0.7, colors.black), ("LEFTPADDING", (0, 0), (-1, -1), 6),
                             ("RIGHTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
                    try:
                        style.append(("ROUNDEDCORNERS", [6, 6, 6, 6]))
                    except Exception:
                        pass
                    t.setStyle(TableStyle(style))
                    items += [t, Spacer(1, 3)]
            block = [Spacer(1, gap)] + items + [Spacer(1, gap)]
            return [KeepTogether(block)] if len(items) <= 14 else block
        from .statbox import frame_of
        style = frame_of(next((c[6:] for c in cls.split() if c.startswith("sbs-s-")), "double"), self.box_styles, "double")
        mid = ParagraphStyle("sbs_sc", **{**common, "alignment": 1, "fontName": "Body-Bold"})
        head = ParagraphStyle("sbs_sh", **{**common, "alignment": 1, "fontName": "Body-Bold", "fontSize": size * 1.1, "leading": size * 1.5})
        rows, rules = [], []
        for ch in el:
            t, c = _local(ch), (ch.get("class") or "")
            if t == "hr":
                rows.append([Spacer(1, 1)])
                rules.append(("LINEBELOW", (0, len(rows) - 1), (0, len(rows) - 1), 0.5, colors.black))
            else:
                rows.append([Paragraph(inline(ch), head if "sbs-head" in c else mid)])
        rows = rows or [[Paragraph("&nbsp;", mid)]]
        total = self.w * 0.7
        tbl = Table(rows, colWidths=[total], hAlign="CENTER")
        cmds = [("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8)] + rules
        if style == "plain":
            cmds += [("LINEABOVE", (0, 0), (-1, 0), 0.8, colors.black), ("LINEBELOW", (0, -1), (-1, -1), 0.8, colors.black)]
        elif style == "double":
            cmds += [("BOX", (0, 0), (-1, -1), 0.6, colors.black)]
        else:
            cmds += [("BOX", (0, 0), (-1, -1), 0.8, colors.black, None, (3, 2) if style == "console" else None)]
        tbl.setStyle(TableStyle(cmds))
        if style == "double":
            tbl = Table([[tbl]], colWidths=[total + 6], hAlign="CENTER")
            tbl.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1.6, colors.black), ("LEFTPADDING", (0, 0), (-1, -1), 2),
                                     ("RIGHTPADDING", (0, 0), (-1, -1), 2), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
        return [KeepTogether([Spacer(1, gap), tbl, Spacer(1, gap)])]

    def fig(self, el) -> list:
        out = []
        for im in el.iter(f"{{{XHTML}}}img"):
            data = self.images.get(im.get("src", ""))
            if data:
                from PIL import Image as PI
                iw, ih = PI.open(io.BytesIO(data)).size
                s = min(self.w / iw, self.h * 0.6 / ih)
                img = Image(io.BytesIO(data), width=iw * s, height=ih * s)
                img.hAlign = "CENTER"
                out += [img, Spacer(1, 6)]
        cap = el.find(f".//{{{XHTML}}}p")
        if cap is not None:
            out.append(Paragraph(inline(cap), self.st["small"]))
        return out


def strip_unused_fonts(path: Path) -> int:
    """ReportLab always declares the base-14 Helvetica (never used). Remove unused, non-embedded font
    references so KDP's 'all fonts embedded' check sees only embedded fonts. Returns fonts removed."""
    import re

    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import DecodedStreamObject, NameObject
    r = PdfReader(str(path))
    w = PdfWriter(clone_from=r)
    removed = 0
    bad: set[str] = set()   # names of non-embedded fonts (font dicts are shared between pages)
    for page in w.pages:
        for name, f in (page["/Resources"].get("/Font") or {}).items():
            if f.get_object().get("/FontDescriptor") is None:
                bad.add(name[1:])
    for page in w.pages:
        data = page.get_contents().get_data().decode("latin1")
        data2 = data
        for n in bad:  # empty initial-font stub, e.g. "BT /F3 10 Tf 12 TL ET"
            data2 = re.sub(rf"BT /{re.escape(n)} [\d.]+ Tf [\d.]+ TL ET\s*", "", data2)
        if data2 != data:
            st = DecodedStreamObject()
            st.set_data(data2.encode("latin1"))
            page[NameObject("/Contents")] = w._add_object(st)
        fonts = (page["/Resources"].get("/Font") or {})
        fonts = fonts.get_object() if hasattr(fonts, "get_object") else fonts
        for name in list(fonts):
            if name[1:] in bad and not re.search(rf"/{re.escape(name[1:])}\s+[\d.]+\s+Tf", data2):
                del fonts[NameObject(name)]
                removed += 1
    w.add_metadata({"/Title": r.metadata.title or "", "/Author": r.metadata.author or ""})
    with open(path, "wb") as f:
        w.write(f)
    return removed


def build_print_pdf(book: Book, out: Path | None = None, edition: str = "reader") -> dict:
    pr = book.data.get("print") or {}
    trim = tuple(x * inch for x in parse_trim(pr.get("trim") or "6x9"))
    from .typography import resolve as resolve_typography, print_margins, format_chapter_number
    typo = resolve_typography(book)
    size = float(pr.get("font_size", typo.print_size if typo else 11))
    lead = float(pr.get("leading", (typo.line_height if typo else 1.35) * size))
    recto = bool(pr.get("chapters_start_recto", True))
    family = register_fonts(pr.get("fonts"), typo=typo if typo and not pr.get("fonts") else None)
    bld = Builder(book, edition)
    P = [p for p in bld.pages() if p.id != "cover"]
    images = {href: bld.assets.data(path) for path, href in bld.assets.files.items()}
    st = _styles(size, lead, typo=typo, language=book.language)
    out = out or book.base / "output" / f"{book.title.replace(' ', '-')}_print.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    pages, pad = 0, 0
    for attempt in range(4):  # gutter depends on page count, which depends on the gutter
        inner = gutter_for(max(pages, MIN_PAGES))
        if typo:
            margins = print_margins(typo, trim[0], trim[1], inner)
        else:
            margins = (0.75 * inch, 0.75 * inch, inner * inch + 0.125 * inch, 0.5 * inch)
        doc = Doc(str(out), trim, margins, (book.title, book.author))
        w = trim[0] - margins[2] - margins[3]
        h = trim[1] - margins[0] - margins[1]
        conv = Converter(st, images, w, h, box_style=book.box_style, box_styles=book.box_styles)
        toc = TableOfContents()
        toc.levelStyles = [ParagraphStyle("t0", fontName="Body", fontSize=size, leading=lead * 1.3)]
        toc.dotsMinLevel = 0
        story: list = []
        # Chapter (and part) starts may be forced onto a right-hand page. Front matter must not:
        # an h1 on the title, copyright, AI usage or dedication page is not a chapter break.
        FRONT = {"title", "copyright", "ai_disclosure", "dedication", "epigraph", "praise",
                 "contents", "foreword", "preface", "maps"}
        prev_id = None
        for p in P:
            if p.id == "copyright":
                story += [PageBreak(), Spacer(1, h * 0.12)]  # modest inset; the old 55% pushed text onto a new page
            elif p.id == "ai_disclosure" and prev_id == "copyright":
                pass  # no break; KeepTogether below keeps the block on this page or moves it whole
            elif story:
                if p.id in FRONT:
                    story.append(PageBreak())
                else:
                    story += [PageBreak(), Blank()] if recto else [PageBreak()]
            if p.id in ("title", "dedication", "epigraph", "praise") or p.id.startswith("part"):
                story.append(Spacer(1, h * 0.3))
            if p.id == "contents":
                story += [Paragraph("Contents", st["h1_front"]), toc]
                continue
            # Only chapter and part headings are injected here (TOC + chapter sink + recto).
            # Front-matter h1s (book title, Copyright, AI Usage) are converted in place.
            chapterish = p.id.startswith("ch") or p.id.startswith("part")
            if chapterish or (p.in_toc and p.id not in FRONT):
                if p.id.startswith("ch") or (p.in_toc and not p.id.startswith("part")):
                    sink = _em_pts(typo.sink, size) if typo else 0.8 * inch
                    story.append(Spacer(1, max(0.5 * inch, sink)))
                if typo and p.id.startswith("ch"):
                    n = int(p.id[2:])
                    num = format_chapter_number(n, typo.number_style)
                    if typo.ornament:
                        story.append(Paragraph(escape(typo.ornament), st["c"]))
                    if num and typo.show_title:
                        label = f"{escape(num)}<br/>{escape(p.title)}"
                    elif num and not typo.show_title:
                        label = escape(num)
                    else:
                        label = escape(p.title)
                else:
                    label = escape(p.title)
                hd = Heading(label, st["h1"])
                hd.toc = (p.title, p.id.startswith("ch")) if p.in_toc else None
                story.append(hd)
            converted = conv.convert(p.body, skip_h1=chapterish or (p.in_toc and p.id not in FRONT))
            if p.id == "ai_disclosure" and prev_id == "copyright":
                block = [Spacer(1, lead * 1.5), *converted]
                story.append(CondPageBreak(_flow_height(block, w)))
                story += block
            else:
                story += converted
            prev_id = p.id
        story += [Spacer(1, 1)] + [x for _ in range(pad) for x in (PageBreak(), Spacer(1, 1))]
        doc.multiBuild(story)
        pages = doc.page
        if pages < MIN_PAGES and pad == 0:
            pad = MIN_PAGES - pages
            continue
        if gutter_for(pages) * inch + 0.125 * inch == margins[2]:
            break
    try:
        strip_unused_fonts(out)
    except ImportError:
        bld.warnings.append("pypdf not installed; the PDF declares an unused non-embedded Helvetica (pip install pypdf)")
    return {"path": out, "pages": pages, "gutter_in": gutter_for(pages), "font": family, "warnings": bld.warnings}
