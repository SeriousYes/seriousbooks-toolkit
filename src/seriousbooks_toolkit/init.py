"""`seriousbooks init`: scaffold a book project."""
from __future__ import annotations

from pathlib import Path

DIRS = ["chapters", "front", "back", "reference", "images", "cover", "output", "backups"]

TEMPLATE = '''# {title}: book config. See the README for every option.
title: "{title}"
author: "{author}"
language: en
# version: 0.1.0          # enables versioned filenames, build numbers and CHANGELOG.md
# identifier: "urn:isbn:..."   # leave out to get a stable generated id
# subtitle: ""
# series: ""            # series name; with number: 2 the library lists books by series, then number
# number: 1
# status: drafting       # drafting | review | published (shown by `seriousbooks library`)
# master: ../_master     # share author details, copyright wording, Also By list... across books (README: Master folder)
# description: ""
# cover: cover/cover.jpg   # run `seriousbooks cover book.yaml` to generate one

copyright:
  lines:
    - "This is a work of fiction."

# dedication: For ...
# about_author: |
#   A few sentences about you.
# also_by:
#   - title: Another Book
# author_links:
#   - label: Author website
#     url: https://example.com

# Turn any section on or off (defaults: on when content exists; reference sections off in reader builds):
# sections:
#   dedication: true
#   acknowledgments: false
#   world_bible: false     # reference/world-bible.md, only in `build --edition author` unless set true

# kdp:
#   print: true            # also produce a print-ready interior PDF + paperback wrap cover
# print:
#   trim: 6x9
#   paper: white           # white | cream | color | standard_color
#
# typography:              # optional; omit to keep the default stylesheet and no embedded fonts
#   theme: classic         # classic | modern | fantasy | thriller | minimal, or a themes/<name>.yaml file
#   # body_font: eb-garamond
#   # respect_reader: true # leave body size/line-height to the reader (KDP reflowable guidance)
'''

CH1 = "# Chapter One\n\nStart writing here. Add more files named 02-..., 03-... in this folder (.md, .txt or .docx).\n"


def init_project(folder: str | Path, title: str = "My Book", author: str = "Author Name") -> Path:
    root = Path(folder)
    if (root / "book.yaml").exists():
        raise FileExistsError(f"{root / 'book.yaml'} already exists; not overwriting")
    for d in DIRS:
        (root / d).mkdir(parents=True, exist_ok=True)
        (root / d / ".gitkeep").touch()
    (root / "book.yaml").write_text(TEMPLATE.format(title=title, author=author), encoding="utf-8")
    (root / "chapters" / "01-chapter-one.md").write_text(CH1, encoding="utf-8")
    (root / ".gitignore").write_text("output/\nbackups/\n.seriousbooks-state.json\n.env\n", encoding="utf-8")
    return root
