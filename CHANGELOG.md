# Changelog

## 0.2.2

- Print PDF: if the AI Usage page does not fit in the space left on the copyright page, the whole block moves to the next page instead of leaving a leftover sentence behind.
- Word count: documented that chapter titles and scene-break markers are not counted (the 0.2.1 hyphen rule is unchanged; ASCII hyphenated words were already one word).

## 0.2.1
- Print PDF: the book title is back on page 1. Front-matter h1s (title, copyright, AI usage, dedication) no longer trigger chapter page breaks or forced right-hand blanks, so the copyright heading and the AI usage page stay together when they fit. Chapter starts still open on a recto page. EPUB CSS scopes `page-break-before` to chapter headings the same way.
- Word counts treat hyphenated compounds as one word, matching Microsoft Word (`well-known`, `state-of-the-art`, Unicode and non-breaking hyphens; soft hyphens are ignored). Documented in the README.

## 0.2.0
Fixes from a real 33-chapter test build, plus multi-book library and a shared master folder.

### Fixed
- `init`'s placeholder chapter is skipped with a warning once real chapters exist; a build or check of a book with only the placeholder fails.
- Also By: the current book is left out when its title matches an entry's title or the part after `Series:`, ignoring case and punctuation. Entries can be grouped by series with headings (`series`/`books`, or a `series` field per entry); flat lists still work.
- Copyright: custom wording that already starts with `Copyright © YEAR Name` is not printed twice; `all-rights-reserved` prints a full standard paragraph; `license_text` overrides the standard text for any license; the page gets an `h1`, a title line and an author line.
- Every command that takes a config accepts the project folder (`build my-book`). `check --epubcheck` exits 1 when epubcheck is missing (new `--strict` also fails on warnings); install notes and an `epubcheck` extra were added; a system `epubcheck` command is found. `cover -o name` adds `.png` / `.jpg`.
- One shared word counter for `status`, `review`, the build changelog, revision history and the library; documented in the README.
- `dc:title` is the title only, with the subtitle as a refined second title; the title page has an `h1`; the wrap cover reuses the front cover art by default (`--no-art` to opt out); the cover-ratio warning says how to fix it.

### Added
- `seriousbooks library ROOT [--json] [--also-by FILE]`: all projects under a folder with status, series, words, last build, checks and serial schedule. New optional `status:` and `number:` fields.
- GUI: Library view (search, series and status filters, open a book) and Master settings screen.
- Master folder (`master init|link|show`, `master:` key, `SERIOUSBOOKS_MASTER`, `_master/` auto-discovery): author details, copyright wording, Also By list, AI usage and typography defaults and reusable pages shared by every book, deep-merged under each book's own settings.
- `examples/library-demo/`: three invented books sharing one master folder.

## 0.1.0

First public release: EPUB3 builder, KDP checks, print PDF, covers, serial exports, revisions, backups, review, social kit, GUI.
