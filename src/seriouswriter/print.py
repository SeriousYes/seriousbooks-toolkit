"""Print-ready paperback interior PDF for KDP (ReportLab, fonts embedded).

Same sections and order as the EPUB (Builder pages). Margins/gutter follow KDP's page-count table.
Page count of the result feeds the paperback cover spine width.
"""
from __future__ import annotations

import io
from pathlib import Path
from xml.sax.saxutils import escape

from lxml import etree
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Flowable, Frame, Image, PageBreak, PageTemplate, Paragraph,
                                Spacer)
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


def gutter_for(pages: int) -> float:
    for limit, g in GUTTER:
        if pages <= limit:
            return g
    raise ConfigError("KDP paperbacks max out at 828 pages")


def register_fonts(custom: dict | None = None) -> str:
    """Register an embedded TTF family 'Body'. Falls back to the Vera family bundled with ReportLab."""
    import reportlab
    vera = Path(reportlab.__file__).parent / "fonts"
    cands = []
    if custom:
        cands.append([custom.get(k, "") for k in ("regular", "bold", "italic", "bolditalic")])
    cands += FONT_SETS + [[str(vera / n) for n in ("Vera.ttf", "VeraBd.ttf", "VeraIt.ttf", "VeraBI.ttf")]]
    for c in cands:
        if all(p and Path(p).is_file() for p in c):
            for name, p in zip(("Body", "Body-Bold", "Body-Italic", "Body-BoldItalic"), c):
                pdfmetrics.registerFont(TTFont(name, p))
            pdfmetrics.registerFontFamily("Body", normal="Body", bold="Body-Bold", italic="Body-Italic", boldItalic="Body-BoldItalic")
            from reportlab import rl_config
            from reportlab.lib.styles import ParagraphStyle as _PS
            _PS.defaults["fontName"] = "Body"; _PS.defaults["bulletFontName"] = "Body"
            rl_config.canvas_basefontname = "Body"  # nothing may fall back to the non-embedded Helvetica
            return Path(c[0]).stem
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


def _styles(size: float, leading: float):
    base = ParagraphStyle("p", fontName="Body", fontSize=size, leading=leading, alignment=TA_JUSTIFY, firstLineIndent=0.25 * inch,
                          spaceBefore=0, spaceAfter=0, hyphenationLang=None)
    st = {"p": base}
    st["p0"] = ParagraphStyle("p0", parent=base, firstLineIndent=0)
    st["sb"] = ParagraphStyle("sb", parent=base, alignment=TA_CENTER, firstLineIndent=0, spaceBefore=leading, spaceAfter=leading)
    st["c"] = ParagraphStyle("c", parent=base, alignment=TA_CENTER, firstLineIndent=0, spaceAfter=leading * 0.6)
    st["title"] = ParagraphStyle("title", parent=st["c"], fontName="Body-Bold", fontSize=size * 2.4, leading=size * 3, spaceAfter=leading)
    st["h1"] = ParagraphStyle("h1", parent=st["c"], fontName="Body-Bold", fontSize=size * 1.7, leading=size * 2.1, spaceAfter=leading * 1.5)
    st["h2"] = ParagraphStyle("h2", parent=st["c"], fontName="Body-Bold", fontSize=size * 1.2, leading=size * 1.5, spaceBefore=leading, spaceAfter=leading * .5)
    st["dt"] = ParagraphStyle("dt", parent=base, fontName="Body-Bold", firstLineIndent=0, spaceBefore=leading * .6, alignment=0)
    st["dd"] = ParagraphStyle("dd", parent=base, firstLineIndent=0, leftIndent=0.25 * inch, alignment=0)
    st["small"] = ParagraphStyle("small", parent=st["c"], fontSize=size * 0.85, leading=leading * 0.9)
    st["quote"] = ParagraphStyle("quote", parent=base, fontName="Body-Italic", leftIndent=0.4 * inch, rightIndent=0.4 * inch,
                                 firstLineIndent=0, alignment=0, spaceAfter=leading * .6)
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
    def __init__(self, st, images: dict[str, bytes], width: float, height: float):
        self.st, self.images, self.w, self.h = st, images, width, height

    def convert(self, body: str, cls_hint: str = "") -> list:
        root = etree.fromstring(f'<div xmlns="{XHTML}" xmlns:epub="http://www.idpf.org/2007/ops">{body}</div>')
        return self.walk(root, False)

    def walk(self, el, centered: bool) -> list:
        out, st, first = [], self.st, True
        for ch in el:
            t = _local(ch)
            cls = (ch.get("class") or "")
            center = centered or any(k in cls for k in ("title-page", "copyright", "dedication", "epigraph", "center", "part"))
            if t in ("section", "div"):
                if "fig" in cls:
                    out += self.fig(ch)
                else:
                    out += self.walk(ch, center)
                first = True
            elif t == "h1":
                continue  # headings are added by the caller so they can carry the TOC entry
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
                    style = st["p0"] if first else st["p"]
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
    size = float(pr.get("font_size", 11))
    lead = float(pr.get("leading", size * 1.35))
    recto = bool(pr.get("chapters_start_recto", True))
    family = register_fonts(pr.get("fonts"))
    bld = Builder(book, edition)
    P = [p for p in bld.pages() if p.id != "cover"]
    images = {href: bld.assets.data(path) for path, href in bld.assets.files.items()}
    st = _styles(size, lead)
    out = out or book.base / "output" / f"{book.title.replace(' ', '-')}_print.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    pages, pad = 0, 0
    for attempt in range(4):  # gutter depends on page count, which depends on the gutter
        inner = gutter_for(max(pages, MIN_PAGES))
        margins = (0.75 * inch, 0.75 * inch, inner * inch + 0.125 * inch, 0.5 * inch)
        doc = Doc(str(out), trim, margins, (book.title, book.author))
        w = trim[0] - margins[2] - margins[3]
        h = trim[1] - margins[0] - margins[1]
        conv = Converter(st, images, w, h)
        toc = TableOfContents()
        toc.levelStyles = [ParagraphStyle("t0", fontName="Body", fontSize=size, leading=lead * 1.3)]
        toc.dotsMinLevel = 0
        story: list = []
        for p in P:
            if p.id == "copyright":
                story += [PageBreak(), Spacer(1, h * 0.55)]
            elif story:
                story += [PageBreak(), Blank()] if recto else [PageBreak()]
            if p.id in ("title", "dedication", "epigraph", "praise") or p.id.startswith("part"):
                story.append(Spacer(1, h * 0.3))
            if p.id == "contents":
                story += [Paragraph("Contents", st["h1"]), toc]
                continue
            if "<h1>" in p.body:
                if p.id.startswith("ch") or (p.in_toc and not p.id.startswith("part")):
                    story.append(Spacer(1, 0.8 * inch))
                hd = Heading(escape(p.title), st["h1"])
                hd.toc = (p.title, p.id.startswith("ch")) if p.in_toc else None
                story.append(hd)
            story += conv.convert(p.body)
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
