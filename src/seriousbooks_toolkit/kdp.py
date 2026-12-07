"""KDP eBook compliance report for a built EPUB (no network, no extra dependencies).

Rules come from KDP help pages (links in the README): cover specs, hyperlink guidelines,
text guidelines, image and file size limits.
"""
from __future__ import annotations

import os
import re
import shutil
import struct
import subprocess
import zipfile
from dataclasses import dataclass
from posixpath import dirname, join, normpath
from xml.etree import ElementTree as ET

NS = {"opf": "http://www.idpf.org/2007/opf", "dc": "http://purl.org/dc/elements/1.1/"}
OTHER_STORES = ("barnesandnoble.com", "kobo.com", "books.apple.com", "itunes.apple.com", "smashwords.com",
                "play.google.com/store/books", "books.google.com", "draft2digital.com", "scribd.com")
FORMISH = re.compile(r"(subscribe|signup|sign-up|newsletter|mailchi\.mp|forms\.|/form|typeform|substack\.com/subscribe)", re.I)


@dataclass
class Finding:
    level: str  # error | warn | info
    msg: str
    fix: str | None = None  # id of an automatic fix the GUI/CLI can offer, if any

    def __str__(self):
        return f"{self.level.upper():5} {self.msg}"


def image_info(data: bytes) -> dict | None:
    """Format, width, height, colour mode from a JPEG/PNG/GIF/TIFF header."""
    if data[:3] == b"\xff\xd8\xff":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            m = data[i + 1]
            if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
                i += 2
                continue
            seg = struct.unpack(">H", data[i + 2:i + 4])[0]
            if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):
                h, w, n = struct.unpack(">HHB", data[i + 5:i + 10])
                return {"fmt": "jpeg", "w": w, "h": h, "mode": {1: "gray", 3: "rgb", 4: "cmyk"}.get(n, "?")}
            i += 2 + seg
        return {"fmt": "jpeg", "w": 0, "h": 0, "mode": "?"}
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        w, h, depth, ctype = struct.unpack(">IIBB", data[16:26])
        return {"fmt": "png", "w": w, "h": h, "mode": {0: "gray", 2: "rgb", 3: "rgb", 4: "gray", 6: "rgb"}.get(ctype, "?")}
    if data[:6] in (b"GIF87a", b"GIF89a"):
        w, h = struct.unpack("<HH", data[6:10])
        return {"fmt": "gif", "w": w, "h": h, "mode": "rgb"}
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return {"fmt": "tiff", "w": 0, "h": 0, "mode": "?"}
    return None


def check_cover_store(data: bytes, size: int, store: str) -> list[Finding]:
    """Cover advice for a non-KDP store preset (see stores.py)."""
    from .stores import STORES
    st = STORES[store]
    info = image_info(data)
    if not info:
        return [Finding("error", "cover: not a recognisable JPEG/PNG/GIF/TIFF image")]
    out: list[Finding] = []
    w, h = info["w"], info["h"]
    if info["fmt"] not in ("jpeg", "png"):
        out.append(Finding("warn", f"cover is {info['fmt'].upper()}; {st['label']} wants JPEG or PNG"))
    if w and h:
        if min(w, h) < st["cover_min_short"]:
            out.append(Finding("warn", f"cover is {w}x{h}px; {st['label']} asks for at least {st['cover_min_short']} px on the short side"))
        iw, ih = st["cover_ideal"]
        if (w, h) != (iw, ih):
            out.append(Finding("info", f"cover is {w}x{h}px; {iw}x{ih} is a good size for {st['label']}"))
    if info["mode"] == "cmyk":
        out.append(Finding("error", "cover is CMYK; ebook stores need RGB"))
    return out


def check_cover(data: bytes, size: int) -> list[Finding]:
    out: list[Finding] = []
    info = image_info(data)
    if not info:
        return [Finding("error", "cover: not a recognisable JPEG/PNG/GIF/TIFF image")]
    w, h = info["w"], info["h"]
    if info["fmt"] != "jpeg":
        out.append(Finding("warn", f"cover is {info['fmt'].upper()}; KDP's cover upload wants JPEG or TIFF (export a JPEG)"))
    if w and h:
        if h < 1000 or w < 625:
            out.append(Finding("error", f"cover is {w}x{h}px; KDP minimum is 625 wide x 1000 high"))
        if h > 10000 or w > 10000:
            out.append(Finding("error", f"cover is {w}x{h}px; KDP maximum is 10,000 px on either side"))
        if h / w < 1.6:
            out.append(Finding(
                "warn",
                f"the cover is {w} x {h} px (width x height), shorter than KDP wants. "
                "KDP's ideal is 1600 px wide by 2560 px tall (height 1.6 times the width). "
                "Re-export the cover at 1600 x 2560, or use the Cover page to make one.",
                fix="cover-ratio",
            ))
        if (w, h) != (1600, 2560) and not any(f.level == "error" for f in out):
            out.append(Finding("info", f"cover is {w}x{h}px; ideal is 1600x2560 (2500 px high also fine)"))
    if info["mode"] == "cmyk":
        out.append(Finding("error", "cover is CMYK; KDP requires RGB"))
    elif info["mode"] == "gray":
        out.append(Finding("warn", "cover is grayscale; KDP expects RGB"))
    if size >= 50 * 1024 * 1024:
        out.append(Finding("error", "cover file is 50 MB or larger; KDP limit is under 50 MB"))
    return out


def _opf(z: zipfile.ZipFile):
    cont = ET.fromstring(z.read("META-INF/container.xml"))
    path = cont.find(".//{*}rootfile").get("full-path")
    return path, ET.fromstring(z.read(path))


def epub_store(root) -> str:
    """The store preset recorded in the OPF by the build (kdp when absent)."""
    from .stores import normalize
    for m in root.findall(".//opf:metadata/opf:meta", NS):
        if m.get("name") == "seriousbooks-toolkit:store":
            try:
                return normalize(m.get("content"))
            except Exception:  # noqa: BLE001
                return "kdp"
    return "kdp"


def check_epub(path: str, store: str | None = None) -> list[Finding]:
    """Store-aware report. `store` defaults to what the build recorded in the EPUB (kdp if nothing)."""
    from .stores import STORES, is_own, link_store, normalize
    F: list[Finding] = []
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, FileNotFoundError) as e:
        return [Finding("error", f"cannot open EPUB: {e}")]
    names = z.namelist()
    if not names or names[0] != "mimetype" or z.getinfo("mimetype").compress_type != zipfile.ZIP_STORED:
        F.append(Finding("error", "mimetype must be the first entry and stored uncompressed"))
    try:
        opf_path, root = _opf(z)
    except Exception as e:  # noqa: BLE001
        return F + [Finding("error", f"cannot read package document: {e}")]
    store = normalize(store) if store else epub_store(root)
    st = STORES[store]
    kdp = store == "kdp"
    who = "KDP" if kdp else st["label"]
    base = dirname(opf_path)
    ref = lambda href: normpath(join(base, href))  # noqa: E731

    # --- metadata
    def dc(tag):
        el = root.find(f".//dc:{tag}", NS)
        return (el.text or "").strip() if el is not None else ""
    title, lang = dc("title"), dc("language")
    if not title:
        F.append(Finding("error", "metadata: dc:title is empty"))
    elif len(title) > 200 and kdp:
        F.append(Finding("warn", "metadata: title is over KDP's 200 character limit"))
    if not dc("creator"):
        F.append(Finding("error", "metadata: dc:creator (author) is empty"))
    if not re.match(r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$", lang):
        F.append(Finding("error", f"metadata: dc:language {lang!r} is not a valid language code"))
    if not dc("identifier"):
        F.append(Finding("error", "metadata: dc:identifier is empty"))
    desc = dc("description")
    if not desc:
        F.append(Finding("info", f"metadata: no description in the EPUB (you enter it separately on {st['label']}"
                         + (f", max {st['desc_max']} chars)" if st["desc_max"] else ")")))
    elif st["desc_max"] and len(desc) > st["desc_max"]:
        F.append(Finding("warn", f"metadata: description is over {st['label']}'s {st['desc_max']} character limit"))

    # --- navigation
    items = {i.get("id"): i for i in root.findall(".//opf:manifest/opf:item", NS)}
    spine = [items[r.get("idref")].get("href") for r in root.findall(".//opf:spine/opf:itemref", NS) if r.get("idref") in items]
    if not any("nav" in (i.get("properties") or "").split() for i in items.values()):
        F.append(Finding("error", "navigation: no EPUB3 nav document (nav.xhtml)"))
    if not any(i.get("media-type") == "application/x-dtbncx+xml" for i in items.values()):
        F.append(Finding("warn", "navigation: no NCX (toc.ncx); older Kindle readers use it"))
    html_toc = False
    for href in spine:
        txt = z.read(ref(href)).decode("utf-8", "replace")
        t = re.search(r"<title>(.*?)</title>", txt)
        if t and t.group(1).strip().lower() in ("contents", "table of contents") and txt.count("<a ") >= 2:
            html_toc = True
    if not html_toc:
        F.append(Finding("warn", "navigation: no visible Contents page in the reading order ("
                         + ("KDP recommends a linked HTML TOC)" if kdp else "readers expect a linked Contents page)")))
    if not any(re.search(r"copyright", z.read(ref(h)).decode("utf-8", "replace"), re.I) for h in spine[:6]):
        F.append(Finding("warn", "front matter: no copyright page near the start"))

    # --- cover and images
    cov = next((i for i in items.values() if "cover-image" in (i.get("properties") or "").split()), None)
    if cov is None:
        F.append(Finding("warn", f"cover: no cover image in the EPUB ({st['label']} still needs a cover upload)"))
    elif not kdp:
        F += check_cover_store(z.read(ref(cov.get("href"))), z.getinfo(ref(cov.get("href"))).file_size, store)
    else:
        F += check_cover(z.read(ref(cov.get("href"))), z.getinfo(ref(cov.get("href"))).file_size)
    for it in items.values():
        if it.get("media-type", "").startswith("image/") and it is not cov:
            href = it.get("href")
            info = image_info(z.read(ref(href)))
            if not info:
                F.append(Finding("error", f"image {href}: unreadable"))
                continue
            if info["fmt"] != "jpeg" and kdp:
                F.append(Finding("info", f"image {href}: {info['fmt'].upper()}; KDP recompresses non-JPEG images (JPEG preferred)"))
            if info["w"] and info["w"] < 300:
                F.append(Finding("warn", f"image {href}: only {info['w']}px wide; may look blurry"))
            if info["mode"] == "cmyk":
                F.append(Finding("error", f"image {href}: CMYK; convert to RGB"))
    if st["max_mb"] and os.path.getsize(path) > st["max_mb"] * 1024 * 1024:
        F.append(Finding("error", f"file is over {st['label']}'s {st['max_mb']} MB limit"))

    # --- accessibility: image descriptions and schema.org metadata
    no_alt = []
    for href in spine:
        for tag in re.findall(r"<img\b[^>]*>", z.read(ref(href)).decode("utf-8", "replace"), re.I):
            alt = re.search(r'\balt="([^"]*)"', tag)
            if not alt or not alt.group(1).strip():
                no_alt.append(href)
    if no_alt:
        F.append(Finding("warn", f"accessibility: {len(no_alt)} image(s) have no alt text (in {', '.join(sorted(set(no_alt))[:5])}); "
                                 "screen-reader users get nothing for them"))
    props = {m.get("property") for m in root.findall(".//opf:metadata/opf:meta", NS)}
    missing = [p for p in ("schema:accessMode", "schema:accessibilityFeature", "schema:accessibilityHazard",
                           "schema:accessibilitySummary") if p not in props]
    if missing:
        F.append(Finding("info", "accessibility: no " + ", ".join(missing) + " metadata (stores show it to readers who need it)"))

    # --- content scan: scripts, external resources, links
    css_names = [n for n in names if n.endswith(".css")]
    for href in spine + [i.get("href") for i in items.values() if "nav" in (i.get("properties") or "").split()]:
        p = ref(href)
        txt = z.read(p).decode("utf-8", "replace")
        if re.search(r"<script\b|\son[a-z]+\s*=", txt, re.I) or "<form" in txt:
            F.append(Finding("error", f"{href}: scripts/forms are not supported in Kindle eBooks"))
        if re.search(r"<(iframe|object|embed)\b", txt, re.I):
            F.append(Finding("error", f"{href}: iframe/object/embed not supported"))
        if re.search(r'<(img|link|source|script)\b[^>]*\b(src|href)="https?:', txt, re.I):
            F.append(Finding("error", f"{href}: external image/stylesheet (everything must be inside the EPUB)"))
        for url, label in re.findall(r'<a\b[^>]*href="([^"#][^"]*)"[^>]*>(.*?)</a>', txt, re.S):
            if url.startswith("mailto:"):
                if kdp:
                    F.append(Finding("warn", f"{href}: mailto link; KDP may remove it"))
            elif url.startswith("http"):
                shop = link_store(url)
                if kdp and any(s in url for s in OTHER_STORES):
                    F.append(Finding("error", f"{href}: link to another eBook store ({url}); KDP prohibits it"))
                elif not kdp and shop and st["own"] and not is_own(store, url):
                    F.append(Finding("error", f"{href}: link to another eBook store ({url}); {st['label']} rejects books that link to other stores"))
                elif not kdp and shop and not st["own"]:
                    F.append(Finding("warn", f"{href}: link to one store ({url}); other retailers may reject or strip it. "
                                       "Use your own website or a universal book link instead"))
                elif kdp and FORMISH.search(url):
                    F.append(Finding("warn", f"{href}: {url} looks like a sign-up form; KDP prohibits links to forms collecting customer info"))
                if re.match(r"\s*(click here|see more|here|more)\s*$", re.sub(r"<[^>]+>", "", label), re.I):
                    F.append(Finding("warn", f"{href}: non-descriptive link text; {who} wants self-describing link titles"))
            elif not url.startswith(("mailto:", "tel:")):
                target = ref(join(dirname(href), url.split("#")[0]))
                if url.split("#")[0] and target not in names:
                    F.append(Finding("error", f"{href}: broken internal link {url}"))
    for n in css_names:
        css = z.read(n).decode("utf-8", "replace")
        if re.search(r"@import|url\(\s*['\"]?https?:", css):
            F.append(Finding("error", f"{n}: external CSS resources"))
        for m in re.finditer(r"font-size\s*:\s*[^;}]*?\b(\d+(?:\.\d+)?)(px|pt|cm|mm|in|pc)\b", css, re.I):
            F.append(Finding("warn", f"{n}: font-size uses fixed unit {m.group(2)} ({m.group(0).strip()}); "
                               f"{who} reflowable books should use relative units (em, rem, %)"))
        embedded = set()
        for block in re.findall(r"@font-face\s*\{([^}]+)\}", css, re.I):
            fam = re.search(r"font-family\s*:\s*[\"']?([^;\"']+)", block, re.I)
            url = re.search(r"url\(\s*[\"']?([^\"')]+)", block, re.I)
            if fam:
                embedded.add(fam.group(1).strip())
            if url:
                target = normpath(join(dirname(n), url.group(1)))
                if target not in names:
                    F.append(Finding("error", f"{n}: @font-face refers to {url.group(1)} which is not in the EPUB"))
        generics = {"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui",
                    "ui-serif", "ui-sans-serif", "inherit", "initial", "unset", "emoji", "math", "fangsong"}
        css_wo = re.sub(r"@font-face\s*\{[^}]*\}", "", css, flags=re.I)
        for fam in re.findall(r"font-family\s*:\s*([^;}+]+)", css_wo, re.I):
            for name in [x.strip().strip("\"'") for x in fam.split(",")]:
                if name and name.lower() not in generics and name not in embedded:
                    F.append(Finding("warn", f"{n}: font-family {name!r} is not embedded via @font-face"))
        for sel, body in re.findall(r"([^{}]+)\{([^}]*)\}", css):
            if re.fullmatch(r"\s*(body|html|p)\s*", sel):
                for prop in ("color", "background", "background-color"):
                    if re.search(rf"(^|;|\s){prop}\s*:", body):
                        F.append(Finding("warn", f"{n}: '{sel.strip()}' sets {prop}; {who} asks body text to keep reader defaults"))
    return F


def find_epubcheck() -> list[str] | None:
    java = shutil.which("java")
    try:
        import epubcheck
        from pathlib import Path
        jar = Path(epubcheck.__file__).parent / "epubcheck.jar"
        if java and jar.is_file():
            return [java, "-jar", str(jar)]
    except ImportError:
        pass
    if shutil.which("epubcheck"):  # a system install (brew, apt, a wrapper script)
        return ["epubcheck"]
    return None


NO_EPUBCHECK = ("epubcheck not found. Install it with `pip install \"seriousbooks-toolkit[epubcheck]\"` "
                "(or `pip install epubcheck`) and make sure Java is on your PATH, or install the epubcheck command")


def run_epubcheck(path: str, required: bool = False) -> list[Finding]:
    """Run epubcheck. When it is missing: a note normally, an error (non-zero exit) if `required`."""
    cmd = find_epubcheck()
    if not cmd:
        return [Finding("error" if required else "info", NO_EPUBCHECK + ("" if required else "; skipped"))]
    r = subprocess.run([*cmd, path], capture_output=True, text=True, timeout=300)
    out = (r.stdout + r.stderr).strip()
    if r.returncode == 0:
        return [Finding("info", "epubcheck: " + next((l for l in out.splitlines() if l.startswith("Messages:")), "passed"))]
    msgs = [l for l in out.splitlines() if l.startswith(("ERROR", "FATAL", "WARNING"))]
    return [Finding("error", "epubcheck: " + m) for m in msgs[:25]] or [Finding("error", "epubcheck failed:\n" + out[-500:])]


def report(findings: list[Finding], store: str = "kdp") -> str:
    from .stores import STORES, normalize
    name = "KDP" if normalize(store) == "kdp" else STORES[normalize(store)]["label"]
    n = {lv: sum(f.level == lv for f in findings) for lv in ("error", "warn", "info")}
    lines = [str(f) for f in sorted(findings, key=lambda f: ("error", "warn", "info").index(f.level))]
    lines.append(f"{name} check: {n['error']} error(s), {n['warn']} warning(s), {n['info']} note(s)")
    return "\n".join(lines)
