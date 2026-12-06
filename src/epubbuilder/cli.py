"""Command line: epubbuilder build book.yaml | epubbuilder grok book.yaml"""
from __future__ import annotations

import argparse
import sys

from . import __version__
from .build import build_epub
from .config import ConfigError, load_config
from .grok import DEFAULT_MODEL, GrokError
from .grok import run as grok_run


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="epubbuilder", description="Build a KDP-ready EPUB3 from a folder of chapters.")
    ap.add_argument("--version", action="version", version=f"epubbuilder {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="build the EPUB")
    b.add_argument("config")
    b.add_argument("-o", "--output", help="output .epub path (default: out/<title>.epub next to the config)")
    g = sub.add_parser("grok", help="draft description, 7 KDP keywords, character list (needs XAI_API_KEY)")
    g.add_argument("config")
    g.add_argument("-o", "--output", default="grok-suggestions.md")
    g.add_argument("--model", help=f"xAI model id (default: config grok.model, $XAI_MODEL, or {DEFAULT_MODEL})")
    a = ap.parse_args(argv)
    try:
        book = load_config(a.config)
        if a.cmd == "build":
            r = build_epub(book, a.output)
            print(f"wrote {r.path}")
            for w in r.warnings:
                print(f"warning: {w}")
        else:
            print(f"wrote {grok_run(book, a.output, a.model)}  (review it, nothing was applied)")
    except (ConfigError, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except GrokError as e:
        print(f"grok: {e}", file=sys.stderr)
        return 3
    return 0
