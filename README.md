# SeriousBooks Toolkit

[![CI](https://github.com/SeriousYes/seriousbooks-toolkit/actions/workflows/ci.yml/badge.svg)](https://github.com/SeriousYes/seriousbooks-toolkit/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/seriousbooks-toolkit.svg)](https://pypi.org/project/seriousbooks-toolkit/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/SeriousYes/seriousbooks-toolkit/blob/master/LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Discord](https://img.shields.io/badge/Discord-SeriousServer-5865F2?logo=discord&logoColor=white)](https://discord.gg/JqnUaGYPZG)

A universal open-source author toolkit: draft checks to KDP-ready EPUB and print.

**Help wiki:** [github.com/SeriousYes/seriousbooks-toolkit/wiki](https://github.com/SeriousYes/seriousbooks-toolkit/wiki) — short help pages for every part of the app, with screenshots.

**Say hi:** [github.com/SeriousYes/seriousbooks-toolkit/discussions](https://github.com/SeriousYes/seriousbooks-toolkit/discussions) — using the toolkit? Say hello, ask a question or share an idea.

**Discord:** [https://discord.gg/JqnUaGYPZG](https://discord.gg/JqnUaGYPZG) — join SeriousServer and chat in the EPUB Builder channel.

**User guide:** [docs/USER-GUIDE.md](docs/USER-GUIDE.md) — a walkthrough of the app for authors, with screenshots (Windows install, books, covers, Grok, Serial, and more).

Source: [github.com/SeriousYes/seriousbooks-toolkit](https://github.com/SeriousYes/seriousbooks-toolkit).

![Demo: open the sample book, build the EPUB, see the Contents page, a LitRPG box and the Royal Road preview](docs/images/demo.gif)

Give it a folder of chapters (Markdown, `.docx`, plain `.txt`) and one `book.yaml`; it builds a valid **EPUB3** (passes epubcheck) with a visible Contents page, front and back matter, and a KDP compliance report. It also does the paperback interior PDF, covers, launch graphics, web-serial exports, revision history, backups, a draft reviewer and a local GUI.

Everything is optional and runs on your machine. Nothing is ever posted, published or uploaded unless you run an `export` command yourself. AI features (Grok) are optional and degrade to a clear message without an API key.

v0.15.1. The usual command is `seriousbooks` (`python -m seriousbooks_toolkit` and `seriousbooks-toolkit` are aliases).

## Install (Windows)

You do not need to type any commands, install Git, or know what a virtual environment is. For a full walkthrough with screenshots, see the [User guide](docs/USER-GUIDE.md).

1. Download **[Install-SeriousBooks.bat](https://raw.githubusercontent.com/SeriousYes/seriousbooks-toolkit/master/install/windows/Install-SeriousBooks.bat)** (if your browser shows the text of the file, use **Save As** and keep the `.bat` ending).
2. Double-click the downloaded file.
3. If Windows warns that the file came from the internet, click **More info** and then **Run anyway**. The installer is a short open-source script; you can open it in Notepad first if you want to read it.
4. When it says **All set**, close the window. Double-click the new **SeriousBooks Toolkit** shortcut on your Desktop (or in the Start menu). The toolkit opens in your browser.

The installer puts the program in `C:\Users\YourName\seriousbooks` and creates a `_master` folder there for your shared author info, copyright, and Also By list. Your book projects can live in that same folder.

To update later, open the Start menu and choose **Update SeriousBooks Toolkit**. If the toolkit is open, the updater closes it, updates, and opens it again. The toolkit shows a small banner when a new version is out. It checks GitHub at most once a day with a short timeout, says nothing when you're offline, and you can turn it off under **About** (or set `SERIOUSBOOKS_NO_UPDATE_CHECK=1`). To remove the program, choose **Uninstall SeriousBooks Toolkit**. Uninstall never deletes your books or the `_master` folder.

The [latest release](https://github.com/SeriousYes/seriousbooks-toolkit/releases/latest) also has a Windows install zip (**SeriousBooks-Toolkit-0.15.1-windows-install.zip**) with this installer, so you can download it from there too.

### Mac (double-click)

1. Download **[Install-SeriousBooks.zip](https://github.com/SeriousYes/seriousbooks-toolkit/raw/master/install/mac/Install-SeriousBooks.zip)** and double-click it to unzip. You get **Install-SeriousBooks.command**.
2. Double-click **Install-SeriousBooks.command**. The first time, macOS may say it's from an unidentified developer (the script isn't code-signed). If so, **right-click** (or Control-click) the file, choose **Open**, then **Open** again. You can open it in TextEdit first to read it.
3. A Terminal window shows the progress. When it says **All set**, the toolkit opens in your browser.

It installs the toolkit into `~/seriousbooks`, creates your `_master` folder, and adds **SeriousBooks Toolkit** and **Update SeriousBooks Toolkit** to the Applications folder in your home folder (`~/Applications`), plus a Desktop shortcut. Drag the app to your Dock if you like. To update later, open **Update SeriousBooks Toolkit** (or double-click the installer again). If the toolkit is open, the updater closes it, updates, and opens it again. You need Python 3.10 or newer (`python3 --version` in Terminal); if it is missing, the installer tells you how to get it ([python.org](https://www.python.org/downloads/) or `brew install python`).

### Linux (or Mac from a terminal)

```bash
curl -fsSL https://raw.githubusercontent.com/SeriousYes/seriousbooks-toolkit/master/install/mac-linux/install.sh -o install-seriousbooks.sh
chmod +x install-seriousbooks.sh
./install-seriousbooks.sh
```

You can read the script before running it. It installs the toolkit into `~/seriousbooks`, creates your `_master` folder, and adds a launcher (a desktop app on Linux; the same app and Update launcher as above on a Mac). You need Python 3.10 or newer already installed (`python3 --version`). To update later, run the installer again. If the toolkit is open, the updater closes it, updates, and opens it again.

## Install with pip (PyPI)

If you already use Python 3.10 or newer, install the toolkit from [PyPI](https://pypi.org/project/seriousbooks-toolkit/):

```bash
pip install seriousbooks-toolkit
seriousbooks gui
```

To update later, run `pip install --upgrade seriousbooks-toolkit`.

## Advanced (manual install)

```bash
git clone https://github.com/SeriousYes/seriousbooks-toolkit.git
cd seriousbooks-toolkit
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"      # dev adds pytest and epubcheck
# just want epubcheck for `check --epubcheck`?   pip install -e ".[epubcheck]"   (and install Java 11+)
seriousbooks --help           # or: python -m seriousbooks_toolkit --help
```

If you are on Windows, already have Python 3.10+, and would rather not use the installer, you do not need Git. In Command Prompt (you can skip activating a virtual environment):

```
mkdir %USERPROFILE%\seriousbooks
cd /d %USERPROFILE%\seriousbooks
python -m venv .venv
.venv\Scripts\python -m pip install seriousbooks-toolkit
.venv\Scripts\seriousbooks gui
```

If PowerShell will not run `.venv\Scripts\activate` and talks about an execution policy, you do not need to change that policy. Call `.venv\Scripts\python` and `.venv\Scripts\seriousbooks` by their full path, as above.

Python 3.10+. Dependencies: PyYAML, Markdown, python-docx, Pillow, ReportLab, pypdf.

**epubcheck** (the official EPUB validator) is optional but recommended. It needs **Java 11+** on your PATH plus the `epubcheck` Python package (`pip install "seriousbooks-toolkit[epubcheck]"`, or `pip install epubcheck`); a system `epubcheck` command also works. `check --epubcheck` **exits 1 if epubcheck is not installed**, so a CI job can never pass by silently skipping it. `check --strict` also fails on warnings.

## Quick start

```bash
seriousbooks init my-book --title "My Book" --author "Pen Name"   # scaffold + optional author-profile questions
cd my-book    # put chapters in chapters/ (01-intro.md, 02-next.txt, 03-more.docx), edit book.yaml
seriousbooks build .                  # EPUB in output/, KDP report printed (a folder, or book.yaml)
seriousbooks check . --epubcheck
```

Every command that takes a book accepts **the project folder or the config file**: `seriousbooks build my-book` finds `book.yaml` (also `book.yml`, `book.toml`, `seriousbooks.yaml/.yml/.toml`) inside it.

`init` leaves one placeholder chapter (`chapters/01-chapter-one.md`, "Start writing here..."). It is **skipped with a warning once real chapters exist, and a build or check of a book that has only the placeholder fails**, so a stub can never ship as a real chapter.

Try the bundled example: `seriousbooks build examples/sample-book/book.yaml` (a pre-built copy is `examples/sample-book.epub`, all invented content).

## Commands

| Command | What it does |
|---|---|
| `init DIR` | Scaffold `chapters/ front/ back/ reference/ images/ cover/ output/ backups/ book.yaml`; runs the setup questions unless `--yes`/`--no-setup`. |
| `setup` | Author profile wizard: legal name, pen name, license, website, newsletter, socials, AI usage defaults. Saved to `~/.config/seriousbooks-toolkit/author.yaml` (override with `SERIOUSBOOKS_CONFIG_DIR`). New books inherit it; `book.yaml` always wins; `profile: false` or `--no-profile` ignores it. Non-interactive: `setup --yes --legal-name ... --social x=@handle`. |
| `build DIR\|book.yaml` | EPUB3 (`--edition author` adds reference sections, `--print` adds the paperback PDF, `--no-check`, `--no-version`, `--no-snapshot`, `--git-tag`, `--store apple` for a one-off build for another store, `--arc --reviewer NAME --watermark` for an [Advance Reader Copy](#advance-reader-copies-arcs)). |
| `check DIR\|book.yaml\|file.epub` | Store compliance report (KDP unless `store:` or `--store` says otherwise) (`--epubcheck` also runs epubcheck and exits 1 if it is missing; `--strict` fails on warnings too). Exit 1 on errors. For a config it also prints KDP AI-disclosure guidance. |
| `import SOURCE DIR` | Import chapters from a Google Docs export (`.docx`, `.html`, `.zip`, `.md`, `.txt`, `.rtf`) or a Scrivener `.scriv` project into `DIR`'s chapters folder (see [Importing](#importing-from-google-docs-or-scrivener)). `--no-split` keeps one chapter. |
| `print book.yaml` | Paperback interior PDF only. |
| `cover book.yaml` | Typographic eBook cover (`--kind ebook\|wrap\|both`, `--theme midnight\|ember\|forest\|paper\|noir`, `--art file`, `--no-art`, `--grok-art`, `-o path`). `cover generate book.yaml --template classic\|minimal\|bold\|sci-fi` (or `--grok --prompt ... --count N`) writes versioned files in `cover/generated/` (`--use` sets the first as the book cover and keeps the old file). |
| `review book.yaml` | Draft report: repeated words and phrases, AI-isms; `--grok` adds timeline and plot checks. `--fresh` ignores saved chapter summaries and asks Grok again. |
| `grok book.yaml [--task listing\|blurb\|synopsis\|bible]` | Grok drafts for you to review. `listing` (default): description, 7 keywords, tagline, short blurb, characters into `grok-suggestions.md`. `blurb`: back-cover copy, short blurb, tagline, 3 hooks. `synopsis`: a summary per chapter plus short and full synopses. `bible`: characters, places, terms, timeline and open threads, with paste-ready `dramatis_personae:` and `glossary:`. The last three go to `output/grok-TASK.md`. |
| `social book.yaml` | Launch post copy per platform, quote and announcement graphics, TikTok/Reel script ideas in `output/social/`. |
| `writing book.yaml` | Offline writing checks per chapter: repeated words and phrases, -ly adverbs, filler words, long sentences, repeated openers, dialogue tags (LitRPG boxes skipped). `--chapter`, `--kind`, `--summary`, `--fine ID`, `--ignore-word filler:word`. Limits: `writing_checks:` in `book.yaml` or the master `defaults.yaml`. |
| `goals book.yaml` | Word-count goals and streak: new words today and this week, from word-count notes taken on app start, builds and chapter saves (`wordlog.json`). `--daily 1000 --weekly 5000`. |
| `rrstats book.yaml` | Log your Royal Road numbers over time (typed or pasted; nothing is fetched): `--date 2026-12-07 --views 1234 --followers 56`, `--paste-file`, `--import-csv`, `--export`. Stored in `royalroad-stats.csv`. |
| `tracker book.yaml`| | LitRPG stat/inventory tracker: follows levels, attributes, gold, skills and items per character across chapters and flags totals that do not add up, falling levels, items used but never gained and skills with no gain. `--character`, `--warnings`, `--fine ID`. Corrections in `litrpg-tracker.yaml`; `track=off` on a box leaves it out. |
| `codex book.yaml [NAME]` | Offline list of characters, places and recurring names with counts and first/last chapter; `NAME` shows every mention. `--type`, `--export`, `--import-bible`, `--ignore`, `--merge`, `--event 3:Title`. |
| `box-png book.yaml [--chapter N --box N]` | Save a LitRPG box or story block as a PNG picture for social posts (`--list` shows them). |
| `serial export\|schedule\|platforms book.yaml` | Web-serial paste-ready exports, release schedule, `.ics`, checklist. |
| `history`, `snapshot -m`, `diff A B`, `restore REV` | Revision history, word-count trend, readable diffs, safe restore. In the GUI the History page shows the revisions as a sortable table and renders diffs with removed and added words marked. |
| `bump major\|minor\|patch book.yaml` | Bump `version:` in the config. |
| `backup book.yaml`, `export --to dropbox\|gdrive\|rclone` | Timestamped zip with retention; optional cloud upload. |
| `status book.yaml --json` | Machine-readable project summary for dashboards. |
| `library ROOT [--json] [--also-by FILE] [--exclude PATTERN]` | Every toolkit project under a folder in one sorted list (see [Library](#library-many-books)). |
| `master init\|link\|show` | A shared folder of author material every book inherits. `master init` with no path uses `<home>/_master` (see [Master folder](#master-folder-write-it-once)). |
| `gui [book-folder]` | Local browser GUI on 127.0.0.1. |
| `log [--tail N] [--open]` | Show or open the diagnostic log at `<home>/logs/seriousbooks.log`. |

## Project layout

```
my-book/
  book.yaml          settings (see reference below)
  chapters/          .md .txt .docx, natural sort order (2 before 10). Files with "interlude" in the name are interludes.
  front/ back/       optional loose files named like the section: foreword.md, acknowledgments.docx, glossary.md ...
  reference/         author-side notes: world-bible.md, outline.md, questions.md, author-dramatis.md, build-outs/ (folder or file)
  images/ cover/     art, maps, cover.jpg
  notes/             optional serial author notes: <chapter-file-stem>.pre.md / .post.md
  output/ backups/ snapshots/   generated (git-ignored)
```

Chapter titles: Markdown first `# Heading`; `.txt` first line when followed by a blank line; `.docx` first Title/Heading 1; otherwise the file name. `***`, `---` or `* * *` on its own line becomes a scene break (set `scene_break:` to change the mark). Inline images in Markdown (`![alt](../images/x.png)`) are copied into the EPUB.

## Importing from Google Docs or Scrivener

The importer only reads your original; it never changes it. It writes numbered Markdown files (`01-chapter-title.md`, ...) into the book's `chapters/` folder, continuing the numbering if chapters are already there, and never overwrites a file. In the GUI, the New book wizard's Chapters step has **Google Docs export** and **Scrivener project** buttons that do the same thing.

```bash
seriousbooks import "My Novel.docx" my-book        # Google Docs export
seriousbooks import "My Novel.scriv" my-book       # Scrivener project folder
```

**Google Docs.** In your document, give each chapter title the **Heading 1** style (Format > Paragraph styles). Then use **File > Download** and choose **Microsoft Word (.docx)** (best), **Web page (.html, zipped)** or **Markdown (.md)**. Pass the downloaded file to `import` (the `.zip` works as is). Each Heading 1 (or Title) starts a new chapter; italics and bold are kept; `***` lines become scene breaks. A short bit of text before the first heading (a title page) is skipped; a longer one becomes a chapter called "Opening". Images are not imported; put them in `images/` by hand. Plain text and RTF exports split at lines that start with Chapter, Prologue, Epilogue or Part.

**Scrivener (2 or 3, Mac or Windows).** Pass the `.scriv` project folder (on a Mac, it looks like a single file, but you can still drag it into the terminal or pick it in the GUI). The binder order of the Draft/Manuscript folder is kept: each top-level item becomes one chapter, named after its binder title, and the text documents inside a folder are joined with scene breaks. Items with **Include in Compile** unticked are skipped. Text formatting (italics) is not carried over from Scrivener's RTF; the text itself is. Close Scrivener first so the project is fully saved.

## Sections: toggle and order

Every section is on/off individually. Default is "on when there is content for it"; Contents, title page and copyright are always built unless you switch them off (the build then warns).

```yaml
sections:
  dedication: false        # force off
  glossary: true           # force on
  interludes: true         # include chapter files named *interlude*
  part_dividers: true
order: [cover, title_page, copyright, contents, chapters, about_author, also_by]   # optional, must include chapters
```

| Zone | Section ids |
|---|---|
| Front | `cover`, `praise` (off unless enabled), `title_page`, `copyright`, `ai_disclosure` (off unless enabled), `dedication`, `epigraph`, `contents`, `foreword`, `preface`, `maps` |
| Middle | `chapters` with `parts:` dividers, interludes, scene breaks |
| Back | `afterword`, `authors_note`, `acknowledgments`, `dramatis_personae`, `glossary`, `about_author`, `also_by`, `sneak_peek`, `author_links` |
| Author-side (reference/, off in reader builds) | `world_bible`, `outline`, `questions`, `author_dramatis`, `build_outs` |

Author-side sections only appear with `build --edition author` (a separate EPUB with its own identifier, "Author Edition" on the title page and a not-for-distribution line), or when you set one to `true` explicitly. Default order is the table order above.

## Config reference (`book.yaml`)

```yaml
title: "My Book"            # required
subtitle: ""
author: "Pen Name"          # required (or inherited from your profile)
language: en                # BCP 47 code, validated
identifier: "urn:isbn:..."  # optional; default is a stable id from title+author
publisher: ""
description: ""             # dc:description (KDP limit 4000 chars is checked)
subjects: [Fiction]
series: ""                  # used on generated covers
version: 1.0.0              # enables versioned filenames, build numbers, CHANGELOG.md, revision per build
cover: cover/cover.jpg      # jpg/png; PNG, CMYK or gray covers are converted to RGB JPEG
chapters_dir: chapters
scene_break: "* * *"
litrpg:                     # LitRPG boxes and saved looks (see "LitRPG boxes" below)
  box_style: box            # box | double | console | plain
  royalroad_width: 80       # Royal Road box width, percent
  styles:                   # saved looks, used with style=NAME on a box or sign
    ember: {frame: double, bg: "#6a2418"}
extra_css: extra.css        # appended to the default stylesheet (checked by the KDP report)
profile: true               # false = do not inherit ~/.config/seriousbooks-toolkit/author.yaml

copyright:
  year: 2026
  holder: Legal Name         # default: legal/pen name from profile, else author
  license: all-rights-reserved   # cc-by | cc-by-sa | cc-by-nc | cc-by-nc-nd | cc0 | custom
  license_text: ""           # your exact wording; replaces the standard text for ANY license. If it starts with
                             # "Copyright © YEAR Name" that line is not printed twice.
  lines: ["This is a work of fiction."]
dedication: "For ..."        # or front/dedication.md
epigraph: { quote: "...", attribution: "..." }   # or a plain string
foreword: {file: front/foreword.md, title: "Foreword"}   # any text section: text:, file:, or a loose file
dramatis_personae: [{name: A, description: "..."}]
glossary: [{term: X, definition: "..."}]
parts: [{title: "Part One", before: 1, subtitle: ""}]     # before = chapter number or file stem
maps: [{image: images/map.jpg, caption: "...", alt: "..."}]
about_author: "..."
also_by: [{title: Other Book, description: "...", url: "https://..."}]   # this book is omitted automatically
sneak_peek: {title: "Sneak Peek: Next Book", file: back/sneak.md}
author_links: [{label: Website, url: "https://..."}]     # or {Label: url}; newsletter_url: adds a link; duplicate URLs (for example social + custom_links) are kept once
quotes: [{text: "...", attribution: "...", source: "..."}]   # back cover + optional "Praise for" page
tagline: ""
blurb: ""                   # back cover
image_alts: {map.jpg: "Alt text for this file"}
images: {optimize: true, max_width: 1600, max_height: 2560, quality: 85}

ai_disclosure:              # optional AI usage page, shown only with sections: {ai_disclosure: true}
  level: assisted           # human | assisted | cowritten | mostly_ai | fully_ai
  uses: [spellcheck, brainstorming]        # none cover_art illustrations spellcheck line_editing feedback continuity
                                           # formatting blurb marketing translation research brainstorming names audiobook other
  contributions: [concept, plot, drafting, approval]   # concept plot characters worldbuilding drafting revision editing approval cover other
  tools: [Tool name]
  note: "Free text"

kdp: { print: false }       # true = `build` also writes the paperback interior PDF
print: { trim: 6x9, paper: white, font_size: 11, chapters_start_recto: true, pages: 0, fonts: {regular: ..., bold: ..., italic: ..., bolditalic: ...} }
typography:
  theme: classic             # classic | modern | fantasy | thriller | minimal, or themes/<name>.yaml
  # body_font / heading_font / chapter_font: eb-garamond | libre-baskerville | crimson-pro | merriweather | source-sans-3
  #   or a path / {name, regular, italic, bold, bolditalic} to your own .ttf/.otf (keep the license with the book)
  size: 1em                  # EPUB only; relative units (em, rem, %). Ignored when respect_reader is true
  print_size: 11             # points, used in the paperback interior PDF
  line_height: 1.5
  paragraph: indent          # indent | block
  indent: 1.2em
  first_no_indent: true
  align: justify             # justify | left
  hyphenate: true
  respect_reader: true       # do not set body font-size or line-height in the EPUB
  chapter: { number: none, show_title: true, ornament: "", sink: 2em }  # number: none | numeral | word | roman
  drop_cap: false
  first_line_small_caps: false
  scene_break: "* * *"       # or "blank"
grok: { model: grok-4.7, timeout: 600 }  # seconds for the continuity check; or set XAI_TIMEOUT
review: { checks: {repeats: true, phrases: true, aiisms: true, timeline: false, plot: false}, ai_phrases_file: my-phrases.txt }
backup: { keep: 20 }
revisions: { auto: false }  # true = record a revision on every build even without `version`
serial: {...}               # see Web serial
```

## Typography

Add a `typography:` block to `book.yaml` (or pick a theme in the GUI Typography tab) to embed a font and apply typographic settings. If you leave it out, the EPUB keeps the default stylesheet and does not embed fonts, which is the most reader-friendly option.

Built-in themes: **classic** (EB Garamond), **modern** (Source Sans 3, left-aligned, block paragraphs), **fantasy** (Crimson Pro body, EB Garamond headings, drop cap and small-caps first line, chapter words and an ornament), **thriller** (Merriweather, left-aligned, numeral chapter heads), **minimal** (Libre Baskerville, blank scene breaks). You can override any key, or drop a YAML file in the book's `themes/` folder or in `~/.config/seriousbooks-toolkit/themes/`.

Bundled families are SIL Open Font License 1.1 (see `src/seriousbooks_toolkit/fonts/README.md` and each family's `OFL.txt`). They are embedded in the EPUB without obfuscation. Libre Baskerville ships Regular, Italic and Bold only (there is no official Bold Italic; italic or bold is used in its place). You may also point at your own `.ttf` or `.otf` files; the toolkit reminds you to confirm you have the right to embed them and to keep the license with the book.

EPUB CSS uses only relative units (`em`, `rem`, `%`, unitless line-height). With `respect_reader: true` (the default), body font size and line height are left to the Kindle reader, as [KDP's reflowable text guidelines](https://kdp.amazon.com/en_US/help/topic/GH4DRT75GWWAGBTU) ask. Headings, scene breaks, block quotes, in-world letters (` ```letter ` or ` ```text ` fences) and LitRPG boxes (see [LitRPG boxes](#litrpg-boxes)) can still be styled. The print PDF uses the same theme with full typographic control (size in points, trim-based margins, hyphenation, widows and orphans disabled).

The GUI Typography tab shows a live preview (the preview canvas uses a visible base size so you can judge the theme; that size is not written into the EPUB).

## Versioning and revision history

With `version:` set, each `build` bumps a build number (`.seriousbooks-state.json`), names the file `Title_v1.2.0_b7.epub`, appends a `CHANGELOG.md` entry and records a **revision**. `snapshot -m "note"` records one by hand. A revision stores every project file's hash (content in `snapshots/objects`) and word counts per chapter, so `history`, `diff` and `restore` work without git. If git is installed, the book folder is also auto-initialised as a git repo (unless it sits inside another repo, which is never touched) and each revision is committed; `--git-tag` tags builds locally. Nothing is pushed.

```bash
seriousbooks history book.yaml                     # revisions with word-count change
seriousbooks diff book.yaml r3 r5 -o diff.html     # file, word and line level (Markdown or HTML); b may be 'working'
seriousbooks restore book.yaml r3 --file 04_      # one chapter; without --file restores the whole project
```

Restore always takes a safety snapshot first, so you can undo a restore with another restore.

## KDP notes and checks

`check` (and `build`) report problems against KDP's published rules:

- **Cover** ([cover specs](https://kdp.amazon.com/en_US/help/topic/G200645690)): JPEG/TIFF, ideal 1,600 px wide by 2,560 px tall (height 1.6 times the width), minimum 625 × 1,000, maximum 10,000 px, RGB, under 50 MB. If a cover is shorter than that, the check says so in those terms, and the Dashboard can make a taller copy without changing the original file (`seriousbooks cover --fit-kdp` does the same).
- **Links** ([hyperlink guidelines](https://kdp.amazon.com/en_US/help/topic/GQ6JQ7FM6C72HE4X)): no links to other eBook stores or to web forms that collect customer info (newsletter sign-up links are flagged for this reason); descriptive link text; broken internal links.
- **No JavaScript**, forms, iframes or external resources ([Kindle Publishing Guidelines](https://kdp.amazon.com/en_US/help/topic/GU72M65VRFPH43L6)).
- **Text** ([reflowable text guidelines](https://kdp.amazon.com/en_US/help/topic/GH4DRT75GWWAGBTU)): the default CSS leaves body text at reader defaults; colour or background on `body`/`p`, fixed-unit (`px`, `pt`, …) font sizes, and font families that are not embedded via `@font-face` are warned about.
- **Images** ([images](https://kdp.amazon.com/en_US/help/topic/G202169030), [file size](https://kdp.amazon.com/en_US/help/topic/G200735140)): JPEG preferred, auto-converted to RGB and resized by default; 650 MB limit; low-resolution warning.
- **Navigation:** EPUB3 `nav.xhtml` plus NCX plus a visible HTML Contents page in the reading order; copyright page; valid language code; title/author present.
- **AI content** ([Content Guidelines](https://kdp.amazon.com/en_US/help/topic/G200672390)): KDP asks you to disclose *AI-generated* text, images (cover and interior art) or translations when publishing; *AI-assisted* work (you created it; AI edited, checked or helped brainstorm) need not be disclosed. `check book.yaml` maps your `ai_disclosure` answers to those questions. The mapping is guidance, not legal advice; the final answers are yours. The reader-facing AI Usage page is separate from that KDP form.

epubcheck (EPUBCheck 5.x; see Install) is run by `check --epubcheck` and by the test-suite. These checks do not guarantee KDP acceptance; always preview in Kindle Previewer.

## Advance Reader Copies (ARCs)

```bash
seriousbooks build my-book --arc                                  # output/My-Book_ARC.epub
seriousbooks build my-book --arc --reviewer "Pat Lee" --watermark # output/My-Book_ARC_Pat-Lee.epub
seriousbooks build my-book --arc --reviewer "Ana, Bo, Cy"         # one copy per reviewer
```

An ARC has an **Advance Reader Copy — not for sale** page right after the cover, with the title, author, the reviewer's name when you give one, and a short "uncorrected copy, please don't share" note. `--watermark` also puts a small "Advance Reader Copy for NAME — not for sale" line under every chapter heading. Each copy gets its own identifier and file name, and ARC builds don't bump your version or build number or record a revision. In `book.yaml` you can set `arc: {release_date: "June 2027", notice: "Your own wording", watermark: true}`. In the GUI, use **Build ARC** on Build & tools. A watermark discourages sharing, but it isn't copy protection.

## Accessibility

Every EPUB carries accessibility metadata that stores show to readers who need it: `schema:accessMode` (textual, plus visual when there are images), `accessModeSufficient`, `accessibilityFeature` (structural navigation, reading order, resizable text, table of contents, and alternative text when every image has a description), `accessibilityHazard` (none), a plain `accessibilitySummary`, and a `dcterms:conformsTo` statement (EPUB Accessibility 1.1 - WCAG 2.1 Level AA, self-certified by the publisher or author). It passes epubcheck.

Images need a description (alt text): `![A hand-drawn map of the bay](../images/map.jpg)` in Markdown, `alt:` on a map entry, or `image_alts: {map.jpg: "A hand-drawn map of the bay"}` in `book.yaml`. A missing description is a build warning and a `check` warning; `accessibility: {require_alt: true}` turns it into an error that stops the build. To change the defaults:

```yaml
accessibility:
  hazards: [none]          # or flashing, motionSimulation, sound
  summary: "Your own words for readers."
  conforms_to: ""          # make no conformance claim
  certified_by: "Pen Name" # who checked it
# accessibility: false     # leave all of it out
```

The conformance line is your claim, so only keep it if the book really meets it (descriptions for every image, no colour-only meaning, and so on). [Ace by DAISY](https://daisy.github.io/ace/) can check the finished EPUB in more depth.

## Store presets (KDP, Apple, Kobo, Google, Draft2Digital)

Set `store:` in `book.yaml` (or pick **Store** in Book settings; `build --store` and `check --store` override it once):

| `store:` | For | What changes |
|---|---|---|
| `kdp` (default) | Amazon KDP | Every KDP rule above. |
| `apple` | Apple Books | Links to other stores (Amazon too) are errors; author links that point to another store are left out of the book with a warning; cover advice is at least 1400 px on the short side; embedded fonts get Apple's `ibooks:specified-fonts` so they show. |
| `kobo` | Kobo Writing Life | Kobo links are fine, other stores' links are errors; cover advice 1600x2400. |
| `google` | Google Play Books | Google Play links are fine, other stores' are errors; cover at least 640 px on the short side. |
| `d2d`, `generic` | Draft2Digital or any shop | Any single-store link is warned about and author links to a store are left out; use your website or a universal book link. |

For anything other than KDP, the file name gets the store (`My-Book_apple.epub`), so builds for different stores sit side by side; the EPUB records the store, so `check file.epub` uses the right rules. KDP-only limits (title length, 4,000-character description, 650 MB, sign-up-form links, mailto links) apply only to `kdp`. An Also By entry can carry a per-store link: `url_apple:`, `url_kobo:` (and so on) win over `url:` for that store. Store rules change; check each store's current help pages before you upload ([Apple Books asset guide](https://help.apple.com/itc/booksassetguide/), [Kobo Writing Life](https://www.kobo.com/writinglife), [Google Play Books Partner Center help](https://support.google.com/books/partner/), [Draft2Digital](https://draft2digital.com/)).

## Copyright, title page and metadata

The copyright page opens with a small `Copyright` heading (an `h1`, styled subtly), then the title and "by Author" lines, then the copyright line, the license wording and your `lines`. `license: all-rights-reserved` prints a full standard paragraph (no reproduction, storage or transmission without written permission, except for brief review quotations); any other license prints its standard text; `license_text` replaces that wording for every license type. The title page has an `h1` title. In the OPF, `dc:title` is the title only; the subtitle is a second `dc:title` refined with `title-type: subtitle`.

## Also By

`also_by` accepts a flat list, series groups, or both:

```yaml
also_by:
  - title: A Loose Book
  - series: The Example Cycle          # grouped, with a heading; numbered books are ordered
    books:
      - {title: First Book, number: 1, url: https://example.com/1}
      - Second Book
  - {title: Third Book, series: The Example Cycle, number: 3}   # or a series field per entry
```

Without any `series` it is the plain flat list. The current book leaves itself out: the full titles are compared first (ignoring case and punctuation, including "title subtitle" and "title: subtitle"). A colon-split part (`Series: Title`, or the name before a shared subtitle) is used only when that part is unique among the titles, so a shared subtitle is never the matching key.

## How words are counted

One function counts words for `status`, `review`, the build changelog, `history`/snapshots and `library`, so the numbers always agree. It counts **chapter body text only**: markup is stripped (Markdown, HTML, `.docx` formatting), chapter titles, front and back matter and `reference/` sections are not counted, scene-break marks (`* * *`) are not words, interlude files are skipped when `sections.interludes: false`, and the `init` placeholder chapter is skipped. A word is a run of letters or digits, with apostrophes and hyphens kept inside it, the same way Microsoft Word counts: `don't`, `well-known` and `state-of-the-art` are one word each (ASCII hyphen, Unicode hyphen, or non-breaking hyphen; soft hyphens are ignored). An em dash, en dash or a double hyphen (`yes--no`) still splits into two. Chapter titles (the first `# Heading` of a file) and scene-break markers (`* * *`, `---`) are not words, so the total is lower than `wc -w` on the markdown files, which counts those markers and the `#` heading sigil too. Your word processor may also count titles.

## Library: many books

```bash
seriousbooks library ~/books                       # one line per book, grouped by series
seriousbooks library ~/books --json > library.json
seriousbooks library ~/books --also-by planned.yaml
seriousbooks library ~/books --exclude toolkit-test   # skip test copies (repeatable)
```

A project is any folder holding `book.yaml` (or the other config names); `output/`, `backups/`, `snapshots/`, `.git` and dot-folders are skipped, and the walk does not go inside a project. `--exclude PATTERN` is a repeatable glob (for example `--exclude toolkit-test` to skip test copies). A `.seriousbooks-ignore` marker file in a folder also skips that folder. Sorted by series, then `number:`, then title; books without a series come last. Add `status: drafting | review | published` (or your own word) and `number: 2` to a book's `book.yaml`. `--also-by` takes a YAML or JSON list (same shapes as `also_by`, including series groups) so books that are not projects yet still appear, with status `not a toolkit project`; **if you have a master folder its `also-by.yaml` is used by default**. Sixty-five books scan in a couple of seconds; `--epubcheck` also validates each last build (slow, one Java start per book).

`--json` schema (`"schema": "seriousbooks-library/1"`):

```text
{ schema, root, generated (ISO time), master (path|null),
  totals: {books, projects, not_projects, words, chapters, by_status: {status: n}, series: n},
  series: [names, A-Z],
  books: [ {
    is_project (bool), title, subtitle, series ("" if none), number (int|float|null), author,
    path (folder|null), config (file|null),
    status ("drafting"|"review"|"published"|your word|"unset"|"config problem"|"not a toolkit project"),
    listed_status (only for not-a-project rows: the status written in the also-by list),
    chapters (int|null), words (int|null), version, build,
    last_build: {file, built (ISO), edition ("reader"|"author"), size_bytes, stale} | null,
    check: {status ("pass"|"warn"|"fail"|"none"), errors, warnings, epubcheck ("passed"|"failed"|"unavailable"|"not run"), messages[]} | null,
    serial: {drafted, released, buffer_chapters, releases_left, scheduled_on_site, next_release, warnings} | null,
    master (path|null), problem (error text for a broken config | null) } ] }
```

## Master folder: write it once

Put your established author material in one **master folder** and every book inherits it, so nothing is recreated per book.

Your **toolkit home** is `~/seriousbooks` (on Windows, `C:\Users\<you>\seriousbooks`). Override it with `SERIOUSBOOKS_HOME` or `home:` in the setup profile. `seriousbooks master init` with no path creates `<home>/_master` (seeded from your `setup` profile if you have one) and registers it as the default master, so every book uses it unless the book sets `master:` or `master: false`. Existing files are never overwritten. You can still pass a path, e.g. `seriousbooks master init ~/books/_master`. All files are optional:

```text
_master/
  author.yaml      legal_name, pen_name, copyright_name, bio, photo, website, newsletter, social, custom_links
  copyright.yaml   license, license_text (your exact wording), holder, year, lines     (or copyright.md = the exact wording)
  also-by.yaml     your master list of books, flat or grouped by series; each book leaves itself out
  ai-usage.yaml    AI usage page defaults (level, uses, contributions, tools)
  typography.yaml  theme, fonts and sizes shared by every book
  defaults.yaml    any other book.yaml keys (language, publisher, cover_theme, kdp, print ...)
  pages/*.md       reusable pages: about-the-author.md, newsletter.md, afterword.md ...
```

**Pointing a book at a master folder** (any one of these; first hit wins):

1. In that book's `book.yaml`: `master: ../_master` (or run `seriousbooks master link my-book ~/books/_master`, which adds the line). `master: false` opts out.
2. Environment variable `SERIOUSBOOKS_MASTER=~/books/_master`.
3. The setup profile: `seriousbooks setup --master ~/books/_master` (or the GUI's Change location on Master settings). `master init` with no path writes this for you.
4. Nothing to do: a folder named `_master` in the book's folder or any parent folder (for example `~/books/_master` beside `~/books/my-book`) is found automatically. When a book inherits a master this way (or from the environment or setup profile) and `book.yaml` does not set `master:` itself, `build` and `status` print a non-fatal note naming the path. Set `master: false` in `book.yaml` to opt out.

**Precedence:** `book.yaml` > master folder > setup profile > built-in defaults. It is a deep merge: dictionaries merge key by key, so a book states only what differs (for example just `copyright: {holder: Someone Else}`); a list or text value in `book.yaml` replaces the master's. The author's `name`/pen name fills `author:` when a book omits it, `bio` becomes the About the Author text unless the book has its own file or a `pages/about-the-author.md` exists, and the master Also By list is used unless the book sets `also_by:`.

**Reusable pages** are referenced by name from any text section: `about_author: {page: about-the-author}`, `afterword: {page: newsletter}`. A section with no content of its own falls back to a master page with its name (`about-the-author.md` for About the Author). A page can start with `# Title` to set its heading. A missing page name is an error that says where it looked.

`seriousbooks master show my-book` prints every effective value and where it came from (`[book]`, `[master]` or `[setup profile]`); `--json` for tools. `examples/library-demo/` is a runnable invented set: three books sharing `examples/library-demo/_master`.

## Paperback: interior PDF and wrap cover

```yaml
kdp: { print: true }
print: { trim: 6x9, paper: white }
```

`build --print` (or `print`) writes `output/<title>_print.pdf` with ReportLab: embedded TrueType fonts, page numbers and running heads (author on left pages, title on right), chapters starting on right-hand pages, a Contents page with page numbers, the same toggleable sections as the EPUB, no bleed. Inside margins follow [KDP's margin table](https://kdp.amazon.com/en_US/help/topic/GVBQ3CMEQW3W2VL6) by page count (0.375 in up to 150 pages, 0.5 to 300, 0.625 to 500, 0.75 to 700, 0.875 to 828) and the book is padded to the 24-page minimum. Fonts: Liberation Serif or Crimson Text if found on the system, else the Vera family bundled with ReportLab; set `print.fonts` to use your own. Unused non-embedded font references that ReportLab adds are stripped so the PDF has only embedded fonts. The page count is saved and feeds the cover spine.

`cover --kind wrap` builds back + spine + front at 300 DPI as PNG and PDF using [KDP's formulas](https://kdp.amazon.com/en_US/help/topic/G201953020): width = bleed + back + spine + front + bleed, height = bleed + trim height + bleed, bleed 0.125 in; spine = pages x 0.002252 in (white), 0.0025 (cream), 0.002347 (premium color), 0.002252 (standard color). Spine text only at 79+ pages. The back cover holds the blurb, quotes, tagline and a short bio; a 2 x 1.2 in white box at the lower right is left blank for the barcode (or let KDP add its own). The wrap is RGB; KDP prefers CMYK-friendly artwork, so check the preview in KDP's cover tool. Trim sizes: `5x8, 5.25x8, 5.5x8.5, 6x9, 6.14x9.21, 7x10, 8x10, 8.5x11`.

## Covers and Grok art

`cover` makes a typographic KDP-size cover (1600 x 2560 JPEG) from title, subtitle, author and `series`, in five palettes (`midnight`, `ember`, `forest`, `paper`, `noir`) or with `cover generate --template minimal|bold|classic|sci-fi` (palette and bundled-font flags too). `--art file.png` uses your own artwork behind the text. For the paperback wrap, if the book's `cover:` file is real artwork (not a cover this tool generated; those are marked and ignored) it is used as the front art by default, and the command says so; pass `--no-art` for a typographic wrap, or `--art` to pick other art. If your cover already has the title painted on it, use `--no-art`. `-o path` without an extension gets `.png` (wrap) or `.jpg` (eBook). `cover generate --grok` and `--grok-art` ask the xAI images API (`POST https://api.x.ai/v1/images/generations`, model `grok-imagine-image-2.0`, configurable with `XAI_IMAGE_MODEL` / `XAI_IMAGE_URL`; [image generation guide](https://docs.x.ai/docs/guides/image-generation)) for artwork from your description and genre. The typographic engine then letters the title and author on top so the spelling stays sharp. That call is billed by xAI, needs `XAI_API_KEY` (never stored; without a key you get a clear message and the templates still work), and the prompt asks for no text. Generated files go in `cover/generated/`. `--use` (or **Use this cover** in the GUI) points `book.yaml` at the new cover and keeps the old file. When Grok art is used, `ai_disclosure` gains `cover_art`. You are responsible for rights and for answering KDP's AI disclosure questions when you publish.

## Grok features (optional)

Set `XAI_API_KEY` in your environment (never in the repo). Endpoint `https://api.x.ai/v1` (OpenAI-compatible chat completions); model via `grok.model`, `--model` or `XAI_MODEL` (default `grok-4.7`). Without a key every Grok command prints a clear message and exits; `social` falls back to template copy, `review` skips the Grok checks. Results go to a file for you to read; nothing is applied to your book. Manuscript text is chunked per chapter (long books are sampled evenly, so summaries of very long chapters are based on their opening part).

`grok --task blurb|synopsis|bible` (or the **Grok drafts** buttons on Build & tools in the GUI) drafts back-cover copy, chapter summaries and synopses, or a series bible with a character list. Each is one API call billed by xAI.

## Draft review

`review` writes `output/review-report.md`. Local: most repeated words (per chapter and overall, with locations), repeated 2-5 word phrases, and an AI-ism detector using `src/seriousbooks_toolkit/aiisms.txt` (edit it, or add `review.ai_phrases_file`). Grok (opt-in): timeline continuity and plot holes from per-chapter digests (a few chapters at a time, 120-second timeout with one retry), cross-checked against your `reference/` notes. The final continuity check streams the reply, waits up to 10 minutes (set `grok.timeout` / `grok_timeout` in book.yaml, or `XAI_TIMEOUT`), and for long books runs in batches of 12 chapters, then combines them. Chapter summaries are saved in `output/.grok-cache/` so a retry skips unchanged chapters; `--fresh` (or the GUI checkbox) starts from scratch. Progress is printed as each chapter is read, then "Checking continuity...", with `still working... (Ns)` during a long check, then the saved report path. A timeout on the continuity check does not blame your internet connection. Toggle each check with `--only`, `--skip` or `review.checks`.

## Social launch kit

`social` writes `output/social/posts.md` (copy and hashtags per platform, X 280, Bluesky 300, Threads 500) plus PNG graphics: announcement and quote images at Instagram 1080x1080 and 1080x1350, story/TikTok 1080x1920 and X 1600x900, and TikTok/Reel script ideas. It never posts anything.

## Codex

`codex` scans your chapters (no AI, no network) for capitalised names and lists them as characters, places and other recurring names: how many times each appears, per-chapter counts, and the first and last chapter. Add a name after the book to see each chapter that mentions it with a snippet (`seriousbooks codex book.yaml hobb`).

Corrections live in an optional `codex.yaml` next to `book.yaml`:

```yaml
entries:
  - name: Old Hobb
    type: character            # character, place, thing or other
    aliases: [Hobb, Mr. Hobb]  # counted together with the name
    notes: Head keeper.
ignore: [Monday]               # words that are not names
events:                        # story moments for the timeline
  - {chapter: 3, title: The bargain is struck, entries: [Wren Tolliver]}
```

The GUI has a **Codex** page with search, a per-entry chapter list with an **Edit chapter** button, a timeline and exports (`output/codex.md`, `output/codex.csv`). `--import-bible` adds characters and places from `output/grok-bible.md` or `dramatis_personae` without overwriting your entries. See the [User Guide](docs/USER-GUIDE.md#codex-names-places-and-a-timeline).


On a name in the Codex page you can edit the **Name**, **Type**, **Also called** and **Notes** (saved in `codex.yaml`; mentions, list and timeline refresh straight away). **Rename in all chapters...** previews every whole-word, case-aware replacement in the chapter files, lets you untick chapters, and only changes them after you confirm, with backups in `output/.chapter-backups`; the old name stays as an alias unless you untick that. **Create dramatis personae from codex** writes `back/dramatis-personae.md` from the entries you tick (or adds only the missing names to an existing file). Name finding also ignores pronouns and contractions such as "I'm" and possessive "'s", so "I'm Mira Solenne" and "Mira Solenne's" are counted as Mira Solenne.

## Front and back matter and master defaults

In the GUI's **Book settings**, each front/back matter page shows where its words come from (a file in your book, a master page, or generated from a `book.yaml` field). **Edit** opens the file; **Create from default** writes the current generated words into `front/<page>.md` or `back/<page>.md` and sets `sections.<page>.file` so the build uses it; **Use for all books** saves it in the master folder. The build honours `sections.<page>.file` for copyright, dedication, epigraph, dramatis personae, glossary, about the author and the other file-capable pages.

Nearly every Book setting can also have a master default (precedence: `book.yaml` > master folder > built-in). Book settings shows under each field whether the master default is in use, with **Use master default** and **Save as master default**; **Master settings > Book defaults** edits `_master/defaults.yaml` directly. Title, subtitle, description and version stay per book. See the [User Guide](docs/USER-GUIDE.md#front-and-back-matter-where-each-page-comes-from).

## Writing checks

`seriousbooks writing book.yaml` (and the GUI's **Writing checks** page) flags repeated words and phrases, many -ly adverbs, filler words, very long sentences, runs of sentences with the same opener and colourful dialogue tags, per chapter and for the whole book. It is plain counting: no AI, no key, and it skips LitRPG boxes and story blocks. Limits live under `writing_checks:` in `book.yaml`, or once for every book in the master folder's `defaults.yaml` (the book's value wins). Things you mark as fine are kept in `writing-ignore.yaml`. See the [User Guide](docs/USER-GUIDE.md#writing-checks).

## Stat tracker

`seriousbooks tracker book.yaml` (and the GUI's **Stat tracker** page) reads your LitRPG status sheets, level-ups, skills, items and system messages in chapter order, keeps a table per character (levels, attributes, gold, skills, inventory), understands `+10`, `-5`, `15 -> 20`, `15 (+5)`, `New skill: X` and `Used: X`, and warns when totals do not add up, a level goes down, an item is used that was never gained or a skill appears with no gain. Add `track=off` after a box word to leave that box out; record off-page changes and notes in `litrpg-tracker.yaml`. See the [User Guide](docs/USER-GUIDE.md#stat-tracker-for-litrpg).

## Writing goals and streaks

The Dashboard's **Writing goals** card (and `seriousbooks goals book.yaml`) shows new words written today and this week against a daily and weekly goal, your streak of days that met the daily goal, and a chart of the last four weeks. The toolkit notes the book's word count when the Dashboard opens, after a build and when you save a chapter in the editor (`wordlog.json` next to `book.yaml`). Goals go under `word_goals:` in `book.yaml`, or once for every book in the master folder. See the [User Guide](docs/USER-GUIDE.md#writing-goals-and-streaks).

## Reader stats

The GUI's **Reader stats** page (and `seriousbooks rrstats book.yaml`) keeps a log of your Royal Road numbers: total views, average views, followers, favorites, ratings, pages and overall score, each with a date. Paste the statistics panel or type the numbers; charts show them over time and the change since the previous entry, also on the Dashboard. They are stored in `royalroad-stats.csv` next to `book.yaml`, with CSV import and export. Nothing is fetched from Royal Road. See the [User Guide](docs/USER-GUIDE.md#reader-stats-your-royal-road-numbers-over-time).

## Story blocks

Fenced blocks for things that are not plain narration, drawn the right way for each destination (see the [User Guide](docs/USER-GUIDE.md#story-blocks-texts-letters-and-signs)):

````
```chat Wren and Hobb            (also sms, texts, dm)
Wren: Did you do this?
Hobb (8:14 pm): No.             # (time) is a small stamp
[8:15 pm]                       # a line in [brackets] is a centred note
Wren: Which gull?               # add me=Wren after chat to put Wren on the right
```

```letter Tuesday evening        (also note, memo, email, text; the words after it are a date line)
Dear Hobb,

The lamp is out.

-- Wren                         # a last paragraph starting with -- is the signature
```

```sign Lamp Room Rules          (also inscription, plaque, banner, engraving; style=box|double|console|plain)
NO LANTERNS PAST THE SECOND STEP
---
By order of the Harbor Board
```
````

EPUB and paperback use outlines only (no forced colours: e-ink and dark-mode safe; each message names its sender). Royal Road gets tables with inline colours and a block quote for letters (the preview shows nothing removed); AO3, Substack and Patreon get a block quote; plain-text sites get simple lines. Works in `.md`, `.txt` and `.docx` chapters, and in the editor's insert menu.

## LitRPG boxes

Write system messages, status windows, quests, level-ups, skills and items as a fenced block in a Markdown or `.txt` chapter:

````
```quest Goblin Hunt
Objective: Clear the cellar
Reward: 50 XP
You have accepted the quest.
- Bring a torch
---
Time limit: 10:30
```
````

* **Kinds:** `system` (`sys`, `notification`), `stats` (`sheet`, `status`), `quest`, `levelup` (`level-up`), `skill`, `item`. Ordinary code fences are left alone.
* **Title:** after the kind, or the first line of the box, or `# Title`, or `[Title]`. Quest, level-up, skill and item boxes get a default title. `Key: Value` is a row, a line without a colon is a centered message, `- text` a bullet, `---` a divider.
* **`:::kind Title` ... `:::`** is the same thing without backticks. In `.docx` chapters put the opening line, one paragraph per box line and the closing line in their own paragraphs. `.txt` works too.
* **Per-box style:** `style=double|box|console|plain` after the kind. Book default: `litrpg: {box_style: box}` in `book.yaml` (also a selector on the Typography tab).
* **Saved styles:** name your own look under `litrpg: styles:` and use it with `style=name` on any box or sign. `frame` (box, double, console or plain) is the eBook and paperback outline; `bg` (with optional `bar` and `fg`) is the Royal Road and picture colour. If you give only `bg`, a readable text colour and title bar are chosen. Text that would be hard to read on its background is refused with a plain message, and a `style=name` that is not defined only gives a build warning and uses the default look. Also editable on the Typography tab.

  ```yaml
  litrpg:
    styles:
      ember: {frame: double, bg: "#6a2418"}
  ```
* **Pictures (PNG):** `box-png book.yaml --chapter 2 [--box 1] [--list] [--width 1080] [--background dark|light|transparent]` saves any box or story block as a PNG in `output/pictures/` (drawn with Pillow and the bundled fonts, no browser, no network). In the GUI: **Serial > Preview > Save a box as a picture**.

One description, four renderings:

| Where | Result |
|---|---|
| EPUB | `div` with `role="group"` and an `aria-label`, a frame in `currentColor` only (no forced colours: e-ink, sepia and dark-mode readers all work), `page-break-inside: avoid`. Passes epubcheck. |
| Paperback PDF | A framed table in black and white (embedded fonts only), kept together on a page when it fits. |
| Royal Road (`serial`) | A `<table>` with inline `background-color`, `color` and `text-align` only: Royal Road's cleaner strips classes and most CSS but keeps these, and draws its own table border. Mid-tone backgrounds with soft off-white text (never pure white or black, which its themes swap) are readable in both its light and dark themes. Width: `litrpg: {royalroad_width: 80}` (percent). |
| AO3, Substack, Patreon | A block quote with bold labels. |
| Scribble Hub, Wattpad and the other text sites | Bracketed plain lines (`[ Goblin Hunt ]`, then `Objective: Clear the cellar`). |

**Royal Road preview.** In the GUI **Serial** page, **Preview on Royal Road** shows a chapter's copy-ready HTML in an approximation of Royal Road's light theme, dark theme and a phone-width view, and lists what its cleaner would remove (classes, ids, border and shadow CSS, scripts), override (table borders) or make hard to read (pure white or black text, low contrast, tables wider than a phone). The sanitizer rules come from Royal Road's guides and what authors report on its forums, so treat it as a guide and check the site's own Preview before publishing. In code: `seriousbooks_toolkit.rrpreview.sanitize(html)` returns `(clean_html, flags)`.

## Web serial

`serial export book.yaml --platform royalroad --chapters 1-5` writes paste-ready files per platform (clean HTML, or plain text where the editor has no HTML mode; author notes go into a separate file where the site has a notes box). In the GUI each chapter can be previewed as Royal Road will show it (see [LitRPG boxes](#litrpg-boxes)). `serial schedule` plans releases from config, tracks your buffer, writes `schedule.md` with a per-release checklist and `schedule.ics`.

```yaml
serial:
  platforms: { royalroad: {url: "...", tags: [litrpg]}, wattpad: {url: "..."} }
  schedule: { days: [mon, wed, fri], time: "09:00", timezone: America/Phoenix, start: 2026-12-07, per_release: 1 }
  released: 12            # chapters already live
  scheduled_on_site: 3    # chapters you already scheduled inside the site
  buffer_warn: 3
  default_pre_note: ""    default_post_note: ""   notes: {5: {post: "..."}}
```

**No auto-posting, no scraping.** Most of these sites have no public posting API and automation can break their rules. You paste, and use each site's own scheduler. Facts below were checked against each platform's help pages in Dec 2026 and can change; verify before relying on them.

| Platform | Scheduler (per its help pages) | Export |
|---|---|---|
| Royal Road | Scheduled release in the chapter editor (not before story approval); "clean paste" option; HTML editor | HTML + separate author-note files |
| Scribble Hub | Chapter scheduler with timezone; editor has no HTML source mode | plain text |
| Wattpad | Web-only scheduler, up to 1 year ahead, 15 minutes minimum, device timezone | plain text |
| Inkitt | Schedule Manager (interval, days, time); chapters must be added to a schedule | plain text |
| AO3 | No chapter scheduler found in its docs; non-commercial site (no links to Patreon/Ko-fi/stores) | HTML + separate notes |
| Webnovel | Not verified; check the creator portal | plain text |
| Tapas | Reported to be closing March 31, 2027 (secondary source); confirm | plain text |
| Substack | Web-only scheduling, up to 3 months ahead | HTML |
| Patreon | Set publish date on a post | HTML |

Kindle Vella is not included: Amazon closed it on 26 Feb 2025 ([KDP notice](https://kdp.amazon.com/en_US/help/topic/GR2L4AHPMQ44HNQ7)).

## Backups and cloud export

`backup` zips the project (not `output/`, `backups/`, `.git`, `.env`) into `backups/<title>_<timestamp>.zip` and keeps the newest 20 (`backup.keep` / `--keep`). `export --to dropbox|gdrive|rclone [--what backup|epub|both] [--remote ...]` uploads. Credentials come from the environment or your rclone config only:

| Target | Environment |
|---|---|
| Dropbox | `DROPBOX_ACCESS_TOKEN`, or `DROPBOX_REFRESH_TOKEN` + `DROPBOX_APP_KEY` + `DROPBOX_APP_SECRET`; folder via `--remote` or `DROPBOX_FOLDER` (files up to 140 MB) |
| Google Drive | `GDRIVE_ACCESS_TOKEN`, or `GDRIVE_REFRESH_TOKEN` + `GDRIVE_CLIENT_ID` + `GDRIVE_CLIENT_SECRET`; folder via `--remote` or `GDRIVE_FOLDER_ID` |
| rclone | an installed, configured rclone; `--remote name:path` or `RCLONE_REMOTE` |

**Scheduled backups.** Linux/macOS cron (`crontab -e`): `0 21 * * * cd /path/to/my-book && /path/to/.venv/bin/seriousbooks backup book.yaml && /path/to/.venv/bin/seriousbooks export book.yaml --to rclone --remote mydrive:books`. Windows Task Scheduler: create a daily task running `C:\path\.venv\Scripts\seriousbooks.exe backup C:\path\my-book\book.yaml` ("Start in" the book folder), add a second action for `export`. Put credential variables in the task/cron environment, not in the repo.

## GUI and status

`seriousbooks gui` serves a local page at `http://127.0.0.1:<port>/` (random free port unless `--port`) and opens your browser (`--no-browser` to skip). It binds to localhost only, requires a per-run token on every request and checks the Host header. A left sidebar groups the screens: **Library** and **Projects**; for the open book, **Dashboard**, **Book settings**, **Cover**, **Preview**, **Chapters**, **Typography**, **Build & tools**, **History** and **Serial**; then **Master settings** and **About**. The current book's title sits at the top of the sidebar. On a narrow window the sidebar collapses behind a Menu button.

**New book** is a five-step wizard for a first project (it also opens automatically when there are no projects yet): title and author (prefilled from the master), chapters from a folder or files (originals are copied, never moved), front and back matter, an optional cover, then Create book, which writes the folder, runs a build and check, and opens the dashboard with the EPUB and KDP results. **Library** lists every book under a folder (search by title, filter by series or status, click a title to open its dashboard). **Projects** adds an existing folder or creates a new one, defaulting to `<home>/<title-slug>/`. Folder and file fields have a **Browse** button (a native folder picker when the desktop allows it, otherwise a folder list in the page). **Dashboard** shows word, chapter, version, last-build and check-status cards, a words-per-chapter chart, a visual of the last KDP check, files the toolkit made, and draft-review highlights, with dates in a readable local form. Checks the toolkit can fix, such as a short cover, have a **Fix this** button. **Chapters** lists word counts and lets you edit Markdown or text chapters in the toolkit (Save keeps a backup; Word files open in Word). **Serial** is the place to prep web-serial posts: pick a platform, export paste-ready files, and copy each chapter title, body and author note. Nothing is posted from the toolkit. **Book settings** covers metadata, license, On/Off toggles for front and back matter (On includes a section when it has content; an existing explicit on stays on if you save it unchanged), and AI usage. Each field has a short (?) help tip, shown on hover or keyboard focus. **Cover** previews the ebook front and the paperback wrap (with trim, bleed and spine guides you can toggle), shows size / DPI / ratio and a plain-language KDP check, and lets you choose an image, open the cover folder, download, rebuild the wrap, or generate a typographic template or optional Grok-art cover. **Preview** opens the latest built EPUB in an in-app reader (offline, no CDNs): page through the spine with Prev/Next or the arrow keys, a Contents list from the book's nav, a device frame (Kindle Paperwhite, phone or tablet), and preview-only font size and theme (white, sepia, dark). If there is no EPUB yet, or chapters have changed since the last build, a **Build now** button rebuilds it. The reader stays on localhost with the same token checks as the rest of the GUI; documents load in a sandboxed iframe with no scripts. **Master settings** is the one place for established author material: Author, Copyright, Also By, AI usage, typography defaults and reusable pages. The default `<home>/_master` is created and registered on first run (existing files are never overwritten). If an older setup-profile still has author details and `author.yaml` is empty, those details are copied in without overwriting anything. The path is shown read-only, with **Change location** to pick another folder.

Light and dark mode follow the system preference; a Light mode / Dark mode button saves your choice. The GUI calls the same code as the CLI. Long jobs (draft review with Grok, Grok drafts, the social launch kit, cover generation) stream live progress into the output panel and show errors in plain English instead of sitting on "Running...". Closing the last browser tab stops the app after about 30 seconds (it stays running if a build or Grok review is still going, then quits when that finishes). A **Quit** button at the bottom of the sidebar stops it on purpose and tells you you can close the tab. Opening the app again while it is already running brings back the existing window, instead of starting a second copy. Keyboard-operable (sidebar tab roles with arrow keys, skip link), every control labeled, visible focus rings, all status shown as text in a live region, no audio, no network fonts. Saving book settings rewrites `book.yaml` (comments are lost; `book.yaml.bak` keeps the previous copy).

`status book.yaml --json` prints version, build, last build with KDP status, word counts per chapter, serial buffer, last backup and revision info (add `--epubcheck` to include epubcheck).

## Troubleshooting

If a button in the GUI seems stuck, or a command fails, look at the diagnostic log:

- In the GUI: **About** → **Open log**, or **Copy log for support** (the last 200 lines, ready to paste into a bug report).
- On the command line: `seriousbooks log --tail 200`, or `seriousbooks log --open`.

The log is `<toolkit home>/logs/seriousbooks.log` (by default `~/seriousbooks/logs/seriousbooks.log`). It records what you ran, progress, how long it took, and any error, with a full traceback. It never stores your API key or your manuscript text. When you open a bug report, please attach `seriousbooks.log` (or paste the last 200 lines).

Closing the browser tab is enough to stop the app (it quits after a few seconds, or when a running task finishes). You can also click **Quit** at the bottom of the sidebar. Just closing the tab used to leave the app running in the background on Windows; that is fixed.

If you just set `XAI_API_KEY` and the toolkit still says it isn't set, quit the app completely and open it again from the Start menu (or your Applications folder) so it can see the new key.

## Tests

```bash
pytest          # includes an epubcheck run when Java and the epubcheck jar are available
```

The Grok API, cloud APIs and image generation are mocked; no live calls, no money spent. Last verified: see the release notes in the repository history.

## Contributing

Bug reports, ideas and pull requests are welcome. Please use invented sample content only — never unpublished manuscripts, personal data, or secrets. See [CONTRIBUTING.md](CONTRIBUTING.md) for dev setup and how to run the tests.

## Support this project (optional)

SeriousBooks Toolkit is optional donationware: free and MIT licensed, with no locked features and no nags. If it helps you, you can chip in here:

- [X Money](https://x.com/i/money/pay/Seriousyes)
- [Ko-fi](https://ko-fi.com/SeriousYes)

The Sponsor button on the GitHub repo points at the same X Money and Ko-fi links.

## Contact

Questions, feedback, bug reports and ideas for new features are welcome:

- X: [@Seriousyes](https://x.com/Seriousyes)
- Instagram: [@yes.serious](https://www.instagram.com/yes.serious/)
- GitHub: [github.com/SeriousYes](https://github.com/SeriousYes)
- Bugs and feature requests: [github.com/SeriousYes/seriousbooks-toolkit/issues](https://github.com/SeriousYes/seriousbooks-toolkit/issues)
- Email: [seriousyes&#64;mail.grokbot.com](mailto:seriousyes@mail.grokbot.com)
- Help wiki: [github.com/SeriousYes/seriousbooks-toolkit/wiki](https://github.com/SeriousYes/seriousbooks-toolkit/wiki)
- Discussions: [github.com/SeriousYes/seriousbooks-toolkit/discussions](https://github.com/SeriousYes/seriousbooks-toolkit/discussions)
- Discord: [https://discord.gg/JqnUaGYPZG](https://discord.gg/JqnUaGYPZG) (SeriousServer)

## Feedback

Using SeriousBooks Toolkit? I'd love to hear from you. Say hi, share what you're making, ask a question or suggest an idea in the [Discussions](https://github.com/SeriousYes/seriousbooks-toolkit/discussions), or chat on [Discord](https://discord.gg/JqnUaGYPZG) (SeriousServer). For bugs and feature requests, use the [issue tracker](https://github.com/SeriousYes/seriousbooks-toolkit/issues), where there are short forms for both. Please don't post unpublished manuscript text, API keys or personal data.

## License

MIT, copyright Yes Serious. See [`LICENSE`](https://github.com/SeriousYes/seriousbooks-toolkit/blob/master/LICENSE).
