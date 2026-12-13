# Changelog

## Unreleased

- Discord: links to the SeriousServer Discord ([https://discord.gg/JqnUaGYPZG](https://discord.gg/JqnUaGYPZG), with an EPUB Builder channel) in the README (badge, near the top, Contact and Feedback), the user guide (top and Contact), the GUI sidebar and About page (next to **Help wiki** and **Say hi**), the issue "choose a template" page, the PyPI project links (from the next release) and the wiki.
- Feedback: GitHub Discussions are on, with a welcome post, [👋 Using SeriousBooks Toolkit? Say hi!](https://github.com/SeriousYes/seriousbooks-toolkit/discussions/1). A **Say hi** link to the Discussions is in the README (near the top, Contact, and a new **Feedback** section), on the GUI About page (a **Say hi** card next to **Help wiki**), in the sidebar (next to **Help wiki**), in the user guide and in the wiki. The issue forms gained a "What happened?" field and an optional `book.yaml` snippet field (with a no-private-text warning), and the "choose a template" page now links to the Discussions and the help wiki.

## 0.15.1

- Help wiki: links to the [help wiki](https://github.com/SeriousYes/seriousbooks-toolkit/wiki) in the README (top and Contact), a **Help wiki** card on the GUI About page, a **Help wiki** link in the sidebar, and a link in the user guide.
- Demo: a short animated demo (open the invented sample book, build the EPUB, see the Contents page, a LitRPG box and the Royal Road preview) near the top of the README and in the wiki.
- PyPI: the package is set up for PyPI (`pip install seriousbooks-toolkit`), with complete package metadata and a GitHub Actions workflow that publishes to PyPI with Trusted Publishing when a release is published.

## 0.15.0

- Writing checks (no AI): a new **Writing checks** page (and `seriousbooks writing book.yaml`) looks at each chapter and the whole book for words and phrases repeated close together, overused -ly adverbs, filler words (just, really, very, that, suddenly and others; the list can be changed), very long sentences, repeated sentence openers and fancy dialogue tags instead of "said". Each issue shows a snippet with the spot highlighted and an **Open in editor** button that jumps to it. Limits can be set for one book or as a master default for all books. **Mark as fine** hides a false alarm for that book (saved in `writing-ignore.yaml`), and a word can be ignored everywhere. Text inside LitRPG boxes and story blocks is not checked.
- LitRPG stat tracker: a new **Stat tracker** page (and `seriousbooks tracker book.yaml`) reads your stats, level-up, skill and item boxes in chapter order and follows levels, attributes, skills, gold and inventory per character (the character comes from the box title or a `Character:` line). It understands changes such as `+10`, `-5`, `15 -> 20` and "gained 20 gold", and flags totals that do not add up, levels going down, items used but never gained and skills that appear without a gain. A table per character shows the values chapter by chapter; warnings link to the chapter. A box can be left out with `track=off`, and `litrpg-tracker.yaml` holds manual corrections, notes and warnings marked as fine.
- Reader stats (Royal Road): a new **Reader stats** page (and `seriousbooks rrstats book.yaml`) keeps a log of your story's numbers (views, average views, followers, favorites, ratings, pages, score) that you type or paste in, with a date, in `royalroad-stats.csv` next to `book.yaml`. Charts show each number over time and the change since the previous entry; the Dashboard has a small card. You can import and export CSV. Nothing is scraped and you never log in.
- Writing goals and streaks: the Dashboard shows today's and this week's words against your daily and weekly goals, a streak counter (with one day of grace for yesterday) and a chart of the last 28 days. The app records the word count when it starts, when you build and when you save a chapter (`wordlog.json` next to `book.yaml`). Goals can be set for one book or as a master default (`seriousbooks goals book.yaml --daily N --weekly N`).
- Codex: click a name to edit the entry (name, type, other names, notes) right there; the mentions, list and timeline are searched again straight away. **Rename in all chapters** previews every whole-word, case-aware replacement chapter by chapter, lets you untick chapters, and changes files only after you confirm, with backups in `output/.chapter-backups`; the old name stays as an alias unless you untick that. **Create dramatis personae from codex** writes `back/dramatis-personae.md` from the entries you tick (characters by default, first appearance or alphabetical), or, if one already exists, adds only the missing names at the end. Name finding no longer glues pronouns and contractions such as "I'm" onto a name, and possessive "'s" no longer splits an entry in two.
- History: the History page now shows your revisions as a proper table (newest first, sortable, word-count change in green or red) instead of printing a raw Markdown table into the output log. **Show diff** and **Compare with now** show a table of the files that differ and each chapter's text with removed words struck through and added words highlighted. The serial schedule preview is also shown as a formatted page.
- About page and README: a **Contact the author** section with links to X (@Seriousyes), Instagram (@yes.serious), GitHub, the issue tracker for bugs and feature requests, and email (seriousyes&#64;mail.grokbot.com). Links open in your normal web browser.
- The example book gains invented writing-check, stat-tracker, reader-stats and writing-goal examples.

## 0.14.0

- Codex: a new page (and `seriousbooks codex book.yaml`) that lists the characters, places and other recurring names in your chapters, found offline by counting capitalised names (no AI, no key). Each entry shows how often it appears, in which chapters, the first and last chapter and a small chart; click one to read every mention with the words around it and jump to **Edit chapter**. Search, filter by type, and correct the list: change a type, add other names ("Hobb" for "Old Hobb"), add notes, hide words that are not names, count two spellings together or add a name by hand. Corrections are saved in a plain `codex.yaml` next to `book.yaml`. A **Timeline** view shows the book chapter by chapter (new names, busiest names and story events you tag yourself). **Import from series bible** adds characters and places from the Grok series bible or `dramatis_personae` without overwriting your entries, and **Export** writes `output/codex.md` and `output/codex.csv`.
- Story blocks: text messages (` ```chat Name and Name `, then `Name: message` lines; `me=Name` puts that person on the right), letters and notes (` ```letter `, a date line after the word, a last paragraph starting with `--` is the signature) and signs and inscriptions (` ```sign `, centred in a frame, `---` draws a line). They are drawn for each place the chapter goes: the EPUB uses outlines only with each sender named in words (e-ink, sepia and dark-mode safe, still passes epubcheck), the paperback gets rounded outlines and framed signs, Royal Road gets clean tables and a block quote (the preview finds nothing to remove), AO3, Substack and Patreon get a block quote, and plain-text sites get simple lines. They work in `.md`, `.txt` and `.docx` chapters, and the chapter editor's insert menu now offers them next to the LitRPG boxes.
- Saved box styles: name your own look under `litrpg: styles:` in `book.yaml` (or on the Typography page, **Saved box styles**) with a frame for the EPUB and paperback and a background colour for Royal Road and pictures, then use it with `style=name` on any LitRPG box or sign. A text colour and title bar are chosen for readability if you give only a background; unreadable colour pairs are refused with a plain message, and a `style=name` that is not saved only gives a build warning.
- Pictures: `seriousbooks box-png book.yaml --chapter 2 --box 1` (and **Save a box as a picture** under a chapter's Royal Road preview) saves any LitRPG box or story block as a PNG in `output/pictures/` for Patreon or social posts, in dark, light or transparent backgrounds, drawn offline with the fonts that ship with the toolkit.
- Front and back matter: in **Book settings**, every front and back page now says where its words come from (a file in your book, a master page, or generated from a `book.yaml` field). **Edit** opens the file in the editor (with a backup on save); **Create from default** writes the current generated words into `front/` or `back/` and the build uses that file (copyright, dedication, epigraph, dramatis personae, glossary, about the author and the other pages); **Use for all books** saves a page in your master folder. Pages built automatically (Contents, Title page, AI usage, Also By and others) say so and link to where their data is edited.
- Master defaults: nearly every Book setting can now be a default for all your books (title, subtitle, description and version stay per book). The order is the book's own value, then your master default, then the built-in default; books you already have are unchanged. Book settings shows under each field whether the master default or the book's own value is used, with **Use master default** and **Save as master default**, and **Master settings > Book defaults** edits `defaults.yaml` (for example `sections: {dedication: false}`).
- The example book gains a codex file, a sign, a note, a text conversation and a saved style (all invented).

## 0.13.12

- LitRPG boxes: write a system message, stat sheet, quest, level-up, skill or item as a fenced block in a chapter (` ```quest Goblin Hunt `, then a title line if you like, then `Key: Value` lines, plain message lines, `- ` bullets and `---` dividers). `:::kind` works the same without backticks (handy in Word files, where each box line is its own paragraph) and plain `.txt` chapters work too. Ordinary code fences are left alone. Box text is escaped, so nothing in a box can break the page.
- The box is drawn for where it is going. EPUB: a framed, labelled group that uses only the reader's text colour, so it reads on e-ink, sepia and in dark-mode readers, and the example book still passes epubcheck. Paperback PDF: a framed table in black and white, kept on one page when it fits, with only the embedded book fonts. Royal Road copy: a table with inline background and text colours only (no classes, no border CSS) in mid-tone backgrounds with soft off-white text, readable in both Royal Road themes. Other HTML sites: a block quote with bold labels. Plain-text sites: bracketed lines.
- Box looks: `box` (default), `double`, `console` and `plain`. Set the book default under Typography, **LitRPG box style**, or in `book.yaml` (`litrpg: {box_style: double, royalroad_width: 80}`); change one box with `style=double` after the kind.
- Chapter editor: a new **Insert a LitRPG box** menu and button puts a ready-made box at your cursor.
- Serial: **Preview on Royal Road** on each chapter shows the copy-ready HTML in an approximation of Royal Road's light theme, dark theme and a phone-width view, with a list of what Royal Road's cleaner would remove (classes, ids, border and shadow CSS, scripts), override (table borders) or make hard to read (pure white or black text, low contrast, wide tables). It is built from Royal Road's guides and author reports, so check the site's own Preview before publishing. The copy buttons' plain-text fallback now keeps box rows on separate lines.
- The example book has two sample boxes in chapter 1 (invented content).

## 0.13.11

- Grok review: the continuity check (the slow last step on a long book) now runs up to three batches at the same time, and saves each batch's result (and the combined result) next to the chapter summaries, so a rerun skips batches whose chapters have not changed. The Output log says when batches are running together, for example "Checking continuity, batches 1-3 of 3 running". The prompt asks for compact findings, and replies are capped so they cannot run on. You can set a different model just for this step with `grok.continuity_model` in book.yaml, or under Book settings; the default is unchanged (the same model as the rest of the review).
- Jobs now show a progress panel above the Output log: an overall bar with a percent and the time elapsed, a compact grid of cells for chapter summaries, and a small bar for each continuity batch (or Grok draft step) that fills as characters arrive. Cached work is marked done, and skipped or failed items are labeled, not just colored. The text log is still there and can be collapsed.

## 0.13.10

- Files list: skip any path with a dot-named segment (`.grok-cache`, `.chapter-backups`, `.gitkeep`) and `*.bak` files, and show paths with forward slashes so labels and download links stay intact on Windows. Newest first, as before.
- Files list: clicking a text file (`.md`, `.txt`, `.html`, `.json`, `.yaml`, `.csv`) opens it in the toolkit instead of downloading it. Markdown is shown as formatted text (scripts are not run). **Edit** uses the same editor as chapters (a backup is kept; you are warned about unsaved changes), and a small **Download** link is still there. EPUB, PDF, Word and other files still download; images can be previewed.
- Grok drafts (store listing copy, blurb, chapter summaries, series bible): the Output log now shows the same kind of progress as a draft review — whether chapter summaries came from the saved cache, which chapter is being summarized, named steps such as "Writing the series bible, step 2 of 3", and a "Still waiting on Grok..." line about every 30 seconds with the time elapsed and characters received so far. When the job finishes it lists the file it wrote. These drafts use a streamed call with the same idle wait as the continuity check (10 minutes, or `XAI_TIMEOUT` if you set it), not a 2-minute cap, and try once more if the API times out or sends back an empty reply. A large series bible is built from cached chapter summaries in batches, like the review.

## 0.13.9

- Dashboard: a words-per-chapter bar chart (average marked; chapters well above or below it highlighted), a compact chapter list, a visual summary of the last KDP check, a list of files the toolkit made, and draft-review highlights with a small count chart and the first Grok notes. Word counts are the same as everywhere else (chapter body text only). If there is no review yet, the page says how to run one.
- Build checks: the cover-ratio warning now says the cover's width and height plainly, and that KDP's ideal is 1600 px wide by 2560 px tall (height 1.6 times the width). If the toolkit can fix a warning automatically, a **Fix this** button appears. For a short cover, it makes a new 1600×2560 (or same width, height 1.6 times that, capped) JPEG with the art fitted to width, centered on a blurred, slightly darkened backdrop. The original file is never overwritten. A before-and-after preview lets you **Use this cover** (saves `book.yaml` the usual way, with a `.bak`) and then **Rebuild EPUB**. Command line: `seriousbooks cover --fit-kdp` (add `--use` to set it as the book cover).
- Build & tools: the Files list now shows everything in the book's `output/` folder (same rules as the Dashboard: no dot-folders or temp files, newest first, with size, date and a download link). Files from the last run are marked new. If you leave and come back while a task is still running, the Output log keeps showing live progress. While a task is running, buttons that would start another one are disabled, with a short note: Waiting for the current task to finish. If something still tries to start a second task, the message is: Another task is still running (name). Try again when it finishes. Viewing and downloading files is never blocked.
- Chapters: **Edit** opens Markdown and text chapters in the toolkit (monospace editor, live word count, Save and Cancel). Save writes the file safely, keeps a few dated backups under `output/.chapter-backups/`, and warns you if you try to leave with unsaved changes. Word files have **Open in Word**, which opens the file in your usual app. Word counts and the Dashboard refresh after a save.
- Serial: the Serial page is the place to prep web-serial posts (nothing is ever posted). It still builds the schedule and calendar. You can pick a platform (Royal Road, Scribble Hub, and the others), **Export** the paste-ready files, and copy each chapter's title, body, and author note (when there is one). For Royal Road, Copy chapter puts formatted HTML on the clipboard (with a plain-text fallback) so it pastes into the site's editor. A short "Copied" confirmation appears after each copy.

## 0.13.8

- Output log: progress lines from chapters read at the same time no longer run together on one line.


## 0.13.7

- Draft review with Grok: if Grok sends back a blank or unreadable answer for one chapter, the toolkit asks once more, and if it is still blank it skips just that chapter and finishes the review (the report lists skipped chapters). Before, one blank answer stopped the whole review with "could not parse the model reply as JSON". The final continuity step also retries once on a blank answer. The diagnostic log now records each Grok call's finish reason and reply length (never the text).
- GUI: the status message ("Running ...", "Saved", errors) now sits in the sidebar above Quit on wide windows, so it no longer covers buttons in the bottom-right corner. On narrow windows, where the sidebar is a hidden drawer, it still floats at the bottom.


## 0.13.6

- Windows: if the toolkit was opened by a program that started before your xAI key was saved, it now reads `XAI_API_KEY` (and `XAI_TIMEOUT`) from your Windows user settings instead of saying the key is not set.
- Installer: the same-file check from 0.13.5 now works on Windows PowerShell 5.1.


## 0.13.5

- Windows Update: fixed "Cannot overwrite the item ...seriousbooks.ico with itself". When Update runs the installer from your SeriousBooks folder, it no longer tries to copy the icon or the installer onto themselves.


## 0.13.4

- Draft review with Grok: the final continuity check (all chapter summaries at once) no longer uses the same 120-second limit as a single chapter, so a long book does not time out after the chapters already succeeded and then blame your internet. That last call now streams the reply (so a long think does not look like a dead connection), can wait up to 10 minutes (set `grok.timeout` / `grok_timeout` in book.yaml, or the `XAI_TIMEOUT` environment variable), and prints `still working... (Ns)` about every 30 seconds. Books with more than 12 chapters are checked in batches of 12, then combined. Chapter summaries are saved under `output/.grok-cache/` (keyed by the chapter text and the model), so running the review again skips chapters that have not changed. `--fresh` on the command line, or the "Start Grok review from scratch" checkbox in the GUI, clears that cache. If the continuity check still times out, the message is: "Grok took longer than N seconds on the continuity check; your chapter summaries were saved, so running it again will be faster." A real connection error is the only case that mentions the internet.


## 0.13.3

- Closing the last browser tab now stops the app. The page pings the local server every 5 seconds; if no tab has pinged for about 30 seconds (after a short grace period at startup), the server quits. Reloads and extra tabs are fine. A build or Grok review that is still running keeps it alive until that job finishes, then it quits if no tab is open. Closing the Chrome tab used to leave `seriousbooks-gui.exe` running in the background, which also blocked Windows updates (WinError 32).
- A **Quit** button at the bottom of the sidebar stops the server and shows a "You can close this tab" page. If a task is running, it finishes first.
- Opening the app while it is already running opens the existing window instead of starting a second copy. These events are written to the diagnostic log.


## 0.13.2

- Draft review with Grok no longer sits on "Running..." with no output. The GUI now streams live progress (for example "Reading chapter 3 of 42: Title...", then "Checking continuity...", then the saved report path). Errors (missing key, network, timeout, or a crash in the worker) show in the output in plain English and the job ends; it never hangs silently. The same live progress and error handling apply to Grok drafts, the social launch kit, and cover generation. Chapter digest calls run a few at a time (up to 4), each with a 120-second timeout and one retry. The GUI is safe under pythonw on Windows, where stdout can be None.
- Diagnostic log: every command and GUI action is recorded at `<toolkit home>/logs/seriousbooks.log` (rotating, about 1 MB × 5, local-time stamps). It includes the job name, arguments, book path, progress, finish status, duration, and a full traceback on errors. Grok calls are logged as model, task, duration and HTTP status only — never the API key, Authorization headers, or manuscript / prompt text. In the GUI, **About** has **Open log** and **Copy log for support** (last 200 lines). On the command line: `seriousbooks log [--tail N] [--open]`.


## 0.13.1

- Update closes a running toolkit before installing, so Windows no longer fails with WinError 32 (`seriousbooks-gui.exe` is being used by another process) when **Update SeriousBooks Toolkit** is run while the app is open. It prints "Closing SeriousBooks Toolkit so it can update...", waits briefly, and reopens the GUI after a successful update. If the install still cannot replace a file, it says to close the app and retry. The Mac/Linux installer does the same with `pkill`.


## 0.13.0

- A double-click Mac installer: `install/mac/Install-SeriousBooks.command` (also shipped as `Install-SeriousBooks.zip`, so it stays double-clickable after a browser download). It runs the regular `install.sh`, downloading it if needed, then opens the app. The Mac install adds **SeriousBooks Toolkit** and a new **Update SeriousBooks Toolkit** launcher to `~/Applications`. It isn't code-signed, so the first open needs right-click > Open (documented in the README). CI lints it with shellcheck.
- The update banner's instructions on a Mac now point to the Update launcher.

## 0.12.0

- Update notice in the GUI: a small banner says when a newer version is on GitHub and how to get it (on Windows, Start menu > **Update SeriousBooks Toolkit**). It reads the version from the repo's `pyproject.toml` at most once a day, with a 3-second timeout, and says nothing when offline or blocked. "Not now" hides it until the next version. You can turn it off under **About** or with `SERIOUSBOOKS_NO_UPDATE_CHECK=1`. It never downloads or installs anything.

## 0.11.0

- Advance Reader Copies: `seriousbooks build BOOK --arc` adds an "Advance Reader Copy — not for sale" notice page after the cover. `--reviewer NAME` puts the reviewer on the notice and in the file name (`Title_ARC_Name.epub`); repeat it or comma-separate names to get one copy each. `--watermark` adds a "not for sale" line under every chapter heading. Each ARC gets its own identifier, and ARC builds never bump the version or record a revision. `arc:` in `book.yaml` can set `release_date`, `notice` and `watermark`. The GUI's Build & tools page has a **Build ARC** card.

## 0.10.0

- More Grok helpers (optional, `XAI_API_KEY` from the environment only): `seriousbooks grok BOOK --task blurb` drafts back-cover copy, a short blurb, a tagline and three hooks. `--task synopsis` drafts a summary for each chapter plus a short synopsis and a full one that includes the ending. `--task bible` drafts a series bible: characters with roles and relationships, places, terms, a timeline and open threads, plus paste-ready `dramatis_personae:` and `glossary:` YAML. Each writes `output/grok-TASK.md` for you to review and never changes the book. `--task listing` (the default) is the existing description, keywords and characters draft.
- The GUI's Build & tools page has a **Grok drafts** row for all four. The check button is now labelled "Store check with epubcheck".

## 0.9.0

- Accessibility metadata in every EPUB: schema.org `accessMode`, `accessModeSufficient`, `accessibilityFeature`, `accessibilityHazard`, `accessibilitySummary`, and a `dcterms:conformsTo` statement (EPUB Accessibility 1.1 - WCAG 2.1 Level AA) with `a11y:certifiedBy`. It passes epubcheck. You can change or turn it off with `accessibility:` in `book.yaml`.
- Alt text check: images without a description are a build warning and a `check` warning. `accessibility: {require_alt: true}` turns that into an error that stops the build. The "alternative text" feature is only claimed when every image has one.

## 0.8.0

- Store presets: `store: kdp` (default), `apple`, `kobo`, `google`, `d2d` or `generic` in `book.yaml`, a **Store** picker in Book settings, and `build --store` / `check --store` for a one-off. The preset picks which links count as "another store" (errors for Apple, Kobo and Google; warnings for D2D and generic), leaves author links to other stores out of the book with a warning, gives per-store cover advice, applies KDP-only limits only to KDP, adds Apple's `ibooks:specified-fonts` when fonts are embedded, records the store in the EPUB so `check file.epub` uses the right rules, and adds the store to the file name for anything but KDP. Also By entries can carry `url_apple:`, `url_kobo:` and similar per-store links.
- Fix: the New book wizard wrote Windows-style paths (`cover\cover.png`) into `book.yaml` on Windows.

## 0.7.0

- Import chapters from Google Docs and Scrivener. `seriousbooks import SOURCE BOOK` reads a Google Docs export (`.docx`, zipped `.html`, `.md`, `.txt` or `.rtf`) and splits it into chapters at each Heading 1, keeping italics, bold and scene breaks. It also reads a Scrivener `.scriv` project: it follows the Draft binder order, joins a folder's scenes with scene breaks, skips items not included in compile, and converts RTF with the pure-Python `striprtf` package (a new dependency). It writes numbered Markdown chapter files, never overwrites anything, and never changes the original.
- The New book wizard's Chapters step has **Google Docs export** and **Scrivener project** import buttons, with one-line instructions.

## 0.6.0

- New book wizard in the GUI for first-time authors. It opens automatically when there are no projects yet, and a New book button on Projects and Library starts it any time. Five steps with a progress indicator and Back/Next: book basics (author prefilled from the master author.yaml); chapters (pick a folder or .docx/.md/.txt files, or start empty, then reorder with drag or Up/Down and see word counts); front and back matter (On/Off pills with a one-line explanation; dedication can be typed in; Copyright, About, Also By and Follow come from the master); cover (choose an image, or generate later on the Cover page); review and Create book, which writes `<home>/<slug>/book.yaml`, copies the chosen chapters (originals are never moved or deleted), runs the build and KDP check, and lands on the dashboard with links to the EPUB and the check results.
- Book settings fields have a short (?) help tip, shown on hover or keyboard focus (not hover-only).

## 0.5.0

- Preview page in the GUI (under Book): an in-app reader for the book's latest built EPUB, so you can flip through it before uploading to KDP. It runs entirely on your computer, with no CDNs and no scripts in the book pages. The toolkit unzips the EPUB in memory, follows the package spine, and serves each section into a sandboxed iframe with the book's own CSS. Prev/Next and the arrow keys move through the spine, a Contents dropdown comes from the nav, and a location line shows section x of y. You can switch a device frame (Kindle Paperwhite, phone, tablet) and a preview-only font size and theme (white, sepia, dark). If there is no EPUB yet, or chapters have changed since the last build, a Build now button rebuilds it. Paths are sanitised so zip entries cannot escape the book; the preview URLs are localhost-only and token-checked like the rest of the GUI.


## 0.4.0

- Cover page in the GUI (under Book): previews the ebook front cover and the paperback wrap, with toggleable trim, bleed and spine guides, plus thumbnails of other cover assets (audiobook square, launch graphics). Each asset shows its pixel size, DPI, ratio and a KDP check pill (ok, warn or error) in plain words.
- Choose cover image (Browse copies the file into `cover/` and updates `book.yaml`), Open folder, Download, and Rebuild wrap when the page count changes. Previous cover files are kept.
- Generate cover, two modes. Template (free): typographic covers from the title, subtitle, series and author, with Minimal, Bold, Classic and Sci-fi presets, palette and font pickers, and an optional background image. Renders a 1600×2560 ebook front, a matching print wrap (blurb on the back, author on the spine, barcode-safe area left blank) and a 3000×3000 audiobook square, using Pillow and the bundled fonts. Grok art (optional, needs `XAI_API_KEY` from the environment; the key is never stored): a prompt prefilled from the description and genre, 2–4 option cards, typographic lettering overlaid so the text stays crisp. If there is no key, a friendly message links to console.x.ai and nothing crashes. KDP's AI-generated cover disclosure is noted, and `ai_disclosure` is updated with `cover_art` when Grok art is used. Versions are saved in `cover/generated/`.
- CLI: `seriousbooks cover generate [--template NAME | --grok --prompt ...] [--count N]`. The image API is `POST https://api.x.ai/v1/images/generations` with model `grok-imagine-image-2.0` (configurable via `XAI_IMAGE_MODEL` / `XAI_IMAGE_URL`; see https://docs.x.ai/docs/guides/image-generation).

## 0.3.3

- Sidebar section headings (Library, Book, Account) are full-width accent-tinted bands with a left accent bar, so they clearly read as section labels rather than buttons (no hover, pointer or pill shape). Dark mode uses a darker tint with AA contrast.

## 0.3.2

- Sidebar group headings (Library, Book, Account) are clearly section labels: small uppercase, letter-spaced, a muted colour with contrast in light and dark mode, no hover or pointer, more space and a thin divider. They are headings in a `role="group"` with `aria-labelledby`, and are not focusable.

## 0.3.1

- Book settings: front and back matter use a compact On / Off toggle. On means include the section when it has content (`auto`). Off turns it off. A section already set to `on` still shows as On and stays `on` if you save it unchanged. The "(no content yet)" hint stays next to On when there is nothing to include.

## 0.3.0

- GUI restyle: a left sidebar (Library / Projects; the open book's screens; Master settings and About) replaces the wrapping tab bar, with the current title at the top and a Menu drawer on narrow windows.
- Light and dark mode (follows the system, plus a toggle that is remembered), compact label-left forms, stat cards and readable local dates on the Dashboard, status pills, styled tables, and a clear empty state when no book is open.
- Browse buttons on folder and file fields. A native picker is used when a desktop is available; otherwise a folder list in the page. Windows drive letters and `C:\\` paths are handled.
- Toolkit home is `~/seriousbooks` (override with `SERIOUSBOOKS_HOME` or `home:` in the setup profile). `seriousbooks master init` with no path, and the first GUI run, create `<home>/_master` and register it as the default master without overwriting existing files. New GUI projects default to `<home>/<title-slug>/`.
- Master settings is one page for Author, Copyright, Also By, AI usage, typography defaults and reusable pages (the separate Author profile screen is gone). Empty `author.yaml` is filled from an older setup profile without overwriting real values.
- Book settings use an Auto / On table for front and back matter, with a "(no content yet)" hint.


## 0.2.3

- Bare ` ``` ` fences with no language tag no longer crash (`IndexError` in the fence parser). An empty info string is treated as no language, so the block is a normal code fence.
- The library text, JSON and GUI report the real error message for a broken book, not only the status "config problem".
- Also By and the library match on the full title first. A colon-split part is used only when that part is unique among the titles, so a shared subtitle (for example five books ending `: A Tide Romance`) no longer drops every sibling or binds every Also By row to the first project.
- `library --exclude PATTERN` (repeatable glob) skips matching folders, such as test copies in `toolkit-test/`. A `.seriousbooks-ignore` marker file in a folder also skips it.
- When a book inherits a `_master` folder from a parent (or from the environment or setup profile) and `book.yaml` does not set `master:` itself, `build` and `status` print a non-fatal note naming the path and how to opt out with `master: false`.
- The Follow page (and `author_links()`) dedupes links by URL, keeping the first occurrence, so `social` and `custom_links` in author.yaml no longer print every link twice.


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
