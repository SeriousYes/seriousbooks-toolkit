"""Accessibility metadata (schema.org + EPUB Accessibility 1.1) and alt-text checks.

Every build writes accessMode, accessModeSufficient, accessibilityFeature, accessibilityHazard,
accessibilitySummary and a dcterms:conformsTo statement into the OPF. Override in book.yaml:

    accessibility:
      enabled: true                 # false leaves all of it out
      hazards: [none]               # or flashing, motionSimulation, sound (and noFlashingHazard, ...)
      summary: "..."                # your own words
      conforms_to: "EPUB Accessibility 1.1 - WCAG 2.1 Level AA"   # or "" to make no claim
      certified_by: "Pen Name"      # who checked it (default: publisher or author)
      require_alt: false            # true: a missing image description stops the build
"""
from __future__ import annotations

import re

from .config import ConfigError
from .convert import esc

CONFORMS = "EPUB Accessibility 1.1 - WCAG 2.1 Level AA"
HAZARDS = {"none", "unknown", "flashing", "noFlashingHazard", "motionSimulation", "noMotionSimulationHazard",
           "sound", "noSoundHazard"}
IMG = re.compile(r"<img\b[^>]*>", re.I)


def settings(book) -> dict:
    a = book.data.get("accessibility")
    if a is False:
        return {"enabled": False}
    a = dict(a) if isinstance(a, dict) else {}
    hz = a.get("hazards", ["none"])
    hz = [hz] if isinstance(hz, str) else list(hz or ["none"])
    bad = [h for h in hz if h not in HAZARDS]
    if bad:
        raise ConfigError(f"accessibility.hazards: unknown {', '.join(map(str, bad))}. Valid: {', '.join(sorted(HAZARDS))}")
    return {"enabled": a.get("enabled", True) is not False, "hazards": hz,
            "summary": str(a.get("summary") or "").strip(),
            "conforms_to": CONFORMS if a.get("conforms_to") is None else str(a.get("conforms_to") or "").strip(),
            "certified_by": str(a.get("certified_by") or book.publisher or book.author),
            "require_alt": bool(a.get("require_alt", False))}


def missing_alt(pages) -> list[tuple[str, str]]:
    """(page title, image src) for every <img> with no alt text."""
    out = []
    for p in pages:
        for tag in IMG.findall(p.body):
            alt = re.search(r'\balt="([^"]*)"', tag)
            if not alt or not alt.group(1).strip():
                src = re.search(r'\bsrc="([^"]*)"', tag)
                out.append((p.title, src.group(1) if src else "?"))
    return out


def opf_meta(book, pages, has_toc: bool) -> list[str]:
    s = settings(book)
    if not s["enabled"]:
        return []
    imgs = any(IMG.search(p.body) for p in pages)
    all_alt = not missing_alt(pages)
    modes = ["textual"] + (["visual"] if imgs else [])
    feats = ["structuralNavigation", "readingOrder", "displayTransformability"]
    if has_toc:
        feats.append("tableOfContents")
    if imgs and all_alt:
        feats.append("alternativeText")
    summary = s["summary"] or (
        "Reflowable text that readers can resize and restyle, with headings, a logical reading order"
        + (" and a linked table of contents" if has_toc else "")
        + (". Every image has a text description" if imgs and all_alt else "")
        + (". Some images have no text description yet" if imgs and not all_alt else "")
        + (". No known hazards." if s["hazards"] == ["none"] else "."))
    md = [f'<meta property="schema:accessMode">{m}</meta>' for m in modes]
    md.append('<meta property="schema:accessModeSufficient">textual</meta>' if (not imgs or all_alt)
              else '<meta property="schema:accessModeSufficient">textual,visual</meta>')
    md += [f'<meta property="schema:accessibilityFeature">{f}</meta>' for f in feats]
    md += [f'<meta property="schema:accessibilityHazard">{h}</meta>' for h in s["hazards"]]
    md.append(f'<meta property="schema:accessibilitySummary">{esc(summary)}</meta>')
    if s["conforms_to"]:
        md.append(f'<meta property="dcterms:conformsTo" id="conf">{esc(s["conforms_to"])}</meta>')
        md.append(f'<meta property="a11y:certifiedBy" refines="#conf">{esc(s["certified_by"])}</meta>')
    return md
