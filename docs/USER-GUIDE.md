# SeriousBooks Toolkit user guide

This guide is for indie authors who want to use the toolkit's app, not the command line. It is written as text, with screenshots, so you can read it at your own pace. There is no audio or video to follow.

The screenshots use the toolkit's invented sample book, *The Lighthouse at Marrow Bay* by Sam Example. They are not from a real manuscript.

**Version described here:** 0.15.1

**Help wiki:** shorter help pages for every part of the app are on the [wiki](https://github.com/SeriousYes/seriousbooks-toolkit/wiki).

**Say hi:** using the toolkit? Say hello, ask a question or share an idea in the [Discussions](https://github.com/SeriousYes/seriousbooks-toolkit/discussions).

**Discord:** you can also join SeriousServer at [https://discord.gg/JqnUaGYPZG](https://discord.gg/JqnUaGYPZG) and chat in the EPUB Builder channel.

## Contents

- [What the toolkit does](#what-the-toolkit-does)
- [Install on Windows](#install-on-windows)
- [Create or open a book](#create-or-open-a-book)
- [The Dashboard](#the-dashboard)
- [Chapters](#chapters)
- [Book settings](#book-settings)
- [Front and back matter: where each page comes from](#front-and-back-matter-where-each-page-comes-from)
- [Master defaults for book settings](#master-defaults-for-book-settings)
- [Cover](#cover)
- [Preview](#preview)
- [Build & tools](#build--tools)
- [Codex: names, places and a timeline](#codex-names-places-and-a-timeline)
- [Writing checks](#writing-checks)
- [Stat tracker for LitRPG](#stat-tracker-for-litrpg)
- [Writing goals and streaks](#writing-goals-and-streaks)
- [Reader stats: your Royal Road numbers over time](#reader-stats-your-royal-road-numbers-over-time)
- [Story blocks: texts, letters and signs](#story-blocks-texts-letters-and-signs)
- [Grok features (optional)](#grok-features-optional)
- [LitRPG boxes](#litrpg-boxes)
- [Serial](#serial)
- [History and backups](#history-and-backups)
- [The diagnostic log](#the-diagnostic-log)
- [Troubleshooting](#troubleshooting)
- [Mac and Linux](#mac-and-linux)

## What the toolkit does

SeriousBooks Toolkit lives on your computer. You give it a folder of chapters and a few details about the book. It can:

- Build a Kindle-ready EPUB, and an interior PDF for a paperback if you want one
- Check the file against common KDP rules (cover size, links, and so on)
- Let you edit chapters, preview the book, and manage a cover
- Run a draft review, and optionally ask Grok for continuity notes and marketing copy
- Draw LitRPG system messages, stat sheets and quest boxes that look right in the EPUB, the paperback and on Royal Road
- Prep chapters to paste into a web-serial site such as Royal Road or Scribble Hub, and preview how Royal Road will show them

Nothing is posted, published, or uploaded unless you do that yourself. The app opens in your browser at a local address (only on your machine). You can close the tab when you are done, or click **Quit** at the bottom of the sidebar.

## Install on Windows

You do not need Git, and you do not need to type any commands.

1. Download [Install-SeriousBooks.bat](https://raw.githubusercontent.com/SeriousYes/seriousbooks-toolkit/master/install/windows/Install-SeriousBooks.bat). If your browser shows the text of the file, use **Save As** and keep the `.bat` ending.
2. Double-click the downloaded file.
3. If Windows warns that the file came from the internet, click **More info** and then **Run anyway**. The installer is a short open-source script. You can open it in Notepad first and read it if you like.
4. When it says **All set**, close the window.

A **SeriousBooks Toolkit** shortcut is added to your Desktop and to the Start menu (under **SeriousBooks Toolkit**). Double-click it. The toolkit opens in your browser.

The program is installed in `C:\Users\YourName\seriousbooks`. A `_master` folder is created there for author details you reuse (your name, copyright, Also By list). Your book projects can live in that same folder.

### Update

When a new version is out, the app can show a small banner (it checks GitHub at most once a day, says nothing when you are offline, and you can turn this off under **About**).

To update, open the Start menu, find **SeriousBooks Toolkit**, and choose **Update SeriousBooks Toolkit**. If the toolkit is open, the updater closes it, updates, and opens it again. Your books and the `_master` folder are left alone.

### Uninstall

Choose **Uninstall SeriousBooks Toolkit** from the same Start menu folder. This removes the program and its shortcuts. It never deletes your books or the `_master` folder.

A [GitHub Release](https://github.com/SeriousYes/seriousbooks-toolkit/releases) may also attach a Windows install zip, so you can download the installer from there too.

## Create or open a book

When you first open the toolkit with no book yet, a five-step **New book** wizard starts. You can also open it later from the Library.

![The first step of the New book wizard, with fields for title, subtitle, series, and author](images/wizard.png)

1. **Book basics** — a title is enough to get started. The author name is filled in from your master folder when one is set.
2. **Chapters** — pick a folder or files. The toolkit copies them; it does not move or delete your originals. Markdown, plain text, and Word (`.docx`) all work.
3. **Front and back** — optional pages such as a dedication or an about-the-author note.
4. **Cover** — optional. You can add one later.
5. **Review and build** — creates the book folder, runs a first build and check, and opens the Dashboard.

If you already have a book folder (a `book.yaml` file inside it), click **I already have a book folder** on the first step, or go to **Projects** in the sidebar and add the folder. **Library** lists every book under a folder; click a title to open it.

Each book is just a folder on your computer. The usual place after a Windows install is `C:\Users\YourName\seriousbooks\your-book-title`.

## The Dashboard

The Dashboard is the home page for the open book. It shows word and chapter counts, the last build, the last store check, a words-per-chapter chart, a list of files the toolkit made, and highlights from the latest draft review.

![Dashboard for the sample book, with word counts, a chapter chart, a cover warning with a Fix this button, a files list, and review notes](images/dashboard.png)

Word counts are chapter body text only. They do not include chapter titles or scene-break marks.

If a check can be fixed automatically — for example a cover that is shorter than KDP wants — a **Fix this** button appears next to the warning. See [Cover](#cover).

Click a file name in **Files the toolkit made** to open it. Text files open in the toolkit; an EPUB or PDF downloads. See [The file viewer](#the-file-viewer).

The current book's title sits at the top of the sidebar. On a narrow window, the sidebar hides behind a **Menu** button. **Light mode** / **Dark mode** is under the book title. **Quit** is at the bottom of the sidebar.

## Chapters

Open **Chapters** in the sidebar to see every chapter, its word count, and a button for each file.

![Chapter list with Edit buttons on Markdown and text files, and Open in Word on a Word file](images/chapters.png)

- **Edit** appears on Markdown (`.md`) and plain text (`.txt`) chapters. It opens the chapter in the toolkit.
- **Open in Word** appears on Word (`.docx`) chapters. It opens the file in Word (or your usual app for Word files). The toolkit does not edit `.docx` in the page.

![The in-toolkit chapter editor, with the sample chapter text, a word count, and Save and Cancel](images/chapter-editor.png)

Above the editor, **Insert a LitRPG box or story block** adds a ready-made sample (a LitRPG box, text messages, a letter or a sign) where your cursor is. See [LitRPG boxes](#litrpg-boxes) and [Story blocks](#story-blocks-texts-letters-and-signs).

**Save** writes the chapter and keeps a backup (the last few backups are kept automatically). If you click **Cancel** with unsaved changes, you are asked to confirm. The word count on this page uses the same rule as the rest of the toolkit: body text only.

## Book settings

**Book settings** is where you edit the title, author, description, copyright, front and back matter, and other details stored in `book.yaml`.

![Book settings, showing metadata, copyright, and matter text for the sample book](images/settings.png)

Each field has a small **?** tip. Hover over it, or move the keyboard focus to it, to read the tip.

**Front and back matter** uses On/Off toggles. **On** includes a section when it has content. **Off** leaves it out.

**Save settings** rewrites `book.yaml`. Comments in that file are not kept; a copy of the previous file is saved as `book.yaml.bak`.

Near the bottom of the page there is an optional **Grok** section, including a **Continuity model** setting. See [The optional continuity model](#the-optional-continuity-model).

**Master settings** (under Account in the sidebar) is the one place for details you reuse across books: author, copyright, Also By, and similar. New books can inherit them.

## Front and back matter: where each page comes from

Under **Book settings > Front and back matter**, every page has an On/Off switch and a line saying **where its words come from**:

- **File `front/dedication.md`** means the words live in a file in your book. Press **Edit** to open it in the toolkit's editor. Saving keeps a backup, as in Chapters.
- **generated from book.yaml: dedication** means the words come from a setting. Press **Create from default** to write those exact words into a file (`front/` or `back/`, named after the page). The build then uses the file instead, and **Edit** opens it. Nothing is overwritten: if the file already exists, the toolkit uses it and does not touch it.
- **Master page** means the words come from a page in your master folder that every book shares. **Edit master page** opens Master settings. **Use for all books** saves this page in the master folder (the copyright wording, or a page under `pages/`) so your other books use it too. A book's own file still wins.
- **generated from your chapter titles (nothing to edit)** (Contents, Title page, AI usage, Maps, Praise and Also By) are built automatically. The row has a **Go to the field** or **Edit in Master settings** button that takes you to where their data is edited.

For the copyright page, the file holds the wording; the **Copyright** heading, book title and author line stay automatic. The Dramatis personae and Glossary files are simple lists, for example `**Wren**: apprentice keeper.` (one paragraph per line).

![Front and back matter with file paths, Edit and Create from default buttons](images/matter-sources.png)

## Master defaults for book settings

Almost every Book setting can have a default for all your books. The order is always: **the book's own value, then your master default, then the toolkit's built-in default.** Books you already have keep working exactly as before; a master default only fills in values a book does not set.

In **Book settings**, under many fields (language, store, copyright holder and license, dedication, about the author, custom order, AI usage, the continuity model, and every On/Off switch) a small line tells you which one applies:

- **Using the master default: ...** The book has no value of its own.
- **Set for this book. Master default: ...** The book overrides it. **Use master default** removes the book's own value (a copy is kept as `book.yaml.bak`). Save your other edits first.
- **Built-in default.** Nothing is set anywhere yet.

**Save as master default** makes the value you see in the field the default for every book. Where it is stored: copyright settings in `copyright.yaml`, AI usage in `ai-usage.yaml`, typography in `typography.yaml`, everything else in `defaults.yaml`, all inside your master folder (a master folder is created for you if there is none). Title, subtitle, description and version are different for every book, so they have no master default.

![Book settings showing which values come from the master defaults](images/master-defaults-book.png)

For anything not shown on the page, open **Master settings > Book defaults** and write it as YAML using the same names as `book.yaml`. For example, to leave the Dedication off in every book unless a book turns it on:

```yaml
sections:
  dedication: false
```

![The Book defaults card in Master settings](images/master-defaults-card.png)

Front and back matter works the same way: put your about-the-author, copyright wording or any `pages/*.md` page in the master folder once, and every book uses it. A book can still have its own file for a page (see above), which always wins.

## Cover

**Cover** shows the ebook front and the paperback wrap, with size, DPI, and a plain-language KDP check. You can choose an image, open the cover folder, download the front or the wrap, or rebuild the wrap.

![Cover page with a short ebook front (a warning), a paperback wrap preview, and a Generate cover section](images/cover.png)

KDP's ideal ebook cover is 1600 pixels wide by 2560 pixels tall (height 1.6 times the width). If your cover is shorter than that, the check says so in those terms, and a **Fix this** button appears on the Dashboard (and you can also run the same fix from the command line).

**Fix this** makes a new 1600×2560 JPEG (or the same width with height 1.6 times that, within the usual cap). The art is fitted to the width and centered on a blurred, slightly darkened backdrop. The original file is never overwritten.

![Adjust cover for KDP dialog, with the current short cover beside a taller adjusted version, and Cancel and Use this cover buttons](images/cover-fix.png)

Look at the before-and-after preview. **Use this cover** points the book at the new file and keeps the old one. Then **Rebuild EPUB** so the new cover is in the file you upload.

You can also generate a typographic cover from the title, author, and series (no API key needed), or use optional Grok art for a background. Grok art is billed by xAI. Title and author are lettered on top so the spelling stays sharp.

## Preview

**Preview** opens the latest EPUB in an in-app reader on your computer. It does not use the internet.

![Preview of the sample book in a Kindle Paperwhite frame, showing the first chapter](images/preview.png)

Page through the book with **Prev** / **Next** or the arrow keys. The **Contents** list comes from the book itself. You can pick a device frame (Kindle Paperwhite, phone, or tablet) and a preview-only font size and theme (white, sepia, or dark). These choices do not change the EPUB.

If there is no EPUB yet, or chapters have changed since the last build, use **Build now**.

## Build & tools

**Build & tools** runs the same jobs as the command line, with buttons instead of typing.

![Build and tools, with buttons to build the EPUB, run checks and reviews, make covers, write Grok drafts, and a files list](images/build-tools.png)

Common buttons:

- **Build EPUB** — writes the ebook into the book's `output` folder
- **Build EPUB and print PDF** — also writes the paperback interior
- **Store check with epubcheck** — KDP-style checks, plus the official EPUB validator if Java and epubcheck are installed
- **Draft review (local checks)** — repeated words, repeated phrases, and an AI-ism list, with no API key
- **Draft review with Grok** — adds timeline and plot notes; needs an API key (see below)
- **Start Grok review from scratch** — a checkbox. Tick this if you want the review to ignore saved chapter summaries and start over
- **Backup now** and **Record revision** — see [History and backups](#history-and-backups)
- **Grok drafts** — store listing copy, a blurb, chapter summaries, or a series bible. Each one writes a file for you to read. It never changes your book

While a job runs, those buttons wait so you do not start a second job by accident. A progress panel and the Output log show what is happening. See [The progress panel](#the-progress-panel).

### The file viewer

In any **Files the toolkit made** list (Dashboard, Build & tools, or Serial), click a text file (`.md`, `.txt`, `.html`, `.json`, `.yaml`, `.csv`) to open it in the toolkit instead of downloading it.

![The review report opened in the file viewer, with Back, Edit, and Download, and the formatted Markdown report](images/file-viewer.png)

Markdown is shown as formatted text. Scripts in a file are not run. **Edit** uses the same editor as chapters (a backup is kept; you are warned about unsaved changes). A **Download** link is still there.

EPUB, PDF, and Word files still download when you click them. Images can be previewed.

The list skips working folders and leftovers such as `.grok-cache`, chapter backups, and `.bak` files, so you see the files you actually care about.

## Codex: names, places and a timeline

Long books and serials need a list of who and what is where. **Codex** (in the left menu, under Chapters) builds that list for you from your chapters. It works offline, it does not use Grok or any AI, and it never changes your chapters.

![The Codex page with a searchable table of characters and places, how often each is mentioned, and a chart of the chapters they appear in](images/codex-names.png)

- The toolkit looks for capitalised names (such as *Old Hobb* or *Marrow Bay*) and counts them. It shows how many times each name is used, in how many chapters, the first and last chapter, and a small chart of where it appears.
- It guesses whether a name is a character, a place or something else. It can be wrong. Treat the list as a first draft and fix it.
- Type in **Search** to find a name, an alias or a note. **Type** narrows the list to characters, places or things.
- Click a name to see every chapter that mentions it, with the words around each mention. **Edit chapter** opens that chapter in the editor.

![One codex entry, with its type, other names, notes and a snippet from each chapter](images/codex-entry.png)

**Fixing the list.** On a name you can set its type, add other names it goes by (for example *Hobb* for *Old Hobb*), and add a note. **This isn't a name** hides a word that is not a name. **Count together with...** merges two spellings into one entry. **Add a name by hand** covers something the toolkit missed. All of this is saved in a plain file called `codex.yaml` in your book folder (the toolkit keeps a `.bak` copy when it changes). The toolkit never overwrites your corrections when it scans again.

**Editing an entry.** When you click a name, the detail below the list has an **Edit this entry** form for the **Name**, **Type**, **Also called** (aliases) and **Notes**. **Save changes** writes it to `codex.yaml`; your chapters are not touched. The mentions below and the list and timeline are searched again straight away with the new name and aliases. If you rename an entry to a name that already exists, the two become one.

**Rename in all chapters.** Open **Rename in all chapters...** in the entry, type the new name and press **Preview replacements**. You see every place the name appears, chapter by chapter, with what it would become. Only whole words are replaced ("Wren" does not change "Wrench"), and capital letters are matched exactly unless you untick **Match capital letters exactly** (then "MIRA" becomes the new name in capitals). Untick a chapter to leave it alone. Nothing changes until you press **Rename in the ticked chapters** and confirm; each changed chapter is backed up to `output/.chapter-backups` first. The codex entry is renamed too, and the old name stays as an alias unless you untick **Keep ... as an alias**. Word (.docx) chapters cannot be changed here; rename those in Word.

![Editing a codex entry and previewing a rename in all chapters](images/codex-edit-rename.png)

**Create dramatis personae from codex.** The button at the top of the Codex page opens a list of codex entries with tick boxes (characters are ticked by default; entries already in the dramatis personae are marked "already listed"). Choose the order: **First appearance** or **Alphabetical**. **Create dramatis personae** writes `back/dramatis-personae.md` with one line per name, `**Name**: note`, using the entry's note as a short description, points `sections.dramatis_personae.file` at it, turns the page on, and opens it in the editor. If a dramatis personae already exists as a file, the button is **Add missing names**: it adds only the ticked names that are not listed yet, at the end, and never changes text that is already there (a backup is kept). If the dramatis personae is generated from `book.yaml`, the new file starts with that text.

![Choosing codex entries for the dramatis personae](images/codex-dramatis.png)

**Timeline.** Switch to **Timeline** to see the book chapter by chapter: which names appear for the first time, the busiest names, and any story moments you tag yourself ("The lamp goes out"). Pick a chapter, type a short title and press **Add event**.

![The Codex timeline, with new names, tagged events and busiest names for each chapter](images/codex-timeline.png)

**If you used the Grok series bible.** When `output/grok-bible.md` exists (or your book settings list a cast), **Import from series bible** adds those characters and places with their descriptions as notes. It adds only what is missing and never replaces your own entries.

**Export.** **Export codex.md and .csv** writes `output/codex.md` (a readable list plus the timeline) and `output/codex.csv` (for a spreadsheet).

From a terminal: `seriousbooks codex book.yaml` lists names, `seriousbooks codex book.yaml hobb` shows every chapter where a name appears, and `--type place`, `--export`, `--import-bible`, `--ignore NAME`, `--merge SPELLING NAME` and `--event 3:Title` do the rest.

## Writing checks

**Writing checks** (under Book in the sidebar) is a second pair of eyes for writing habits. It works offline by counting words, with no AI and no key. It never changes your chapters.

![Writing checks, listing the flagged habits in a chapter with snippets and buttons](images/writing-checks.png)

It looks at each chapter for:

- **Repeated words and phrases:** the same word again within 25 words, or the same three-word phrase again within 150 words.
- **-ly adverbs:** more than 10 per 1,000 words in a chapter.
- **Filler words:** just, really, very, quite, rather, actually, basically, suddenly, literally, simply, totally, completely, definitely, and `that` (the list is yours to change).
- **Very long sentences:** more than 40 words.
- **Repeated sentence openers:** three or more sentences in a row starting with the same word.
- **Dialogue tags:** when more than 40% of your tags (and at least four) are colourful verbs such as *hissed* or *snarled* instead of *said* or *asked*.

LitRPG boxes and story blocks are left out. Each chapter shows how many things were flagged; open it to see snippets with the words highlighted. **Open in editor** (or **Open spot 1, 2, 3**) opens the chapter editor with the spot selected; **Cancel** or **Save** brings you back to this page.

These are habits, not mistakes. **Mark as fine** hides one thing for good, and **Ignore "word" everywhere** hides a repeated or filler word in every chapter. Both are remembered in `writing-ignore.yaml` next to `book.yaml`; tick **Show ones marked as fine** to bring them back, or delete lines in the file.

**Limits** (at the bottom of the page) sets how picky each check is; 0 turns a check off. Each limit says whether it is the built-in value, a **master default** for all your books, or set for this book. **Save for this book** writes it to `book.yaml` (`writing_checks:`), **Save as master default** writes it to your master folder's `defaults.yaml`, and **Use master default** removes this book's own value. A filler word can have its own limit: `that=12` means that word is flagged above 12 per 1,000 words.

![The Limits panel with master default and per-book settings](images/writing-limits.png)

From a terminal: `seriousbooks writing book.yaml` (add `--chapter 3`, `--kind ly,filler`, `--summary`, `--fine ID` or `--ignore-word filler:suddenly`). The older **Draft review (local checks)** in Build & tools writes a report file; Writing checks is the live version with limits you can change.

## Stat tracker for LitRPG

**Stat tracker** (under Book) reads the LitRPG boxes in your chapters in order and follows each character's levels, attributes, gold, skills and inventory from chapter to chapter. It is plain arithmetic: no AI, no key.

![The stat tracker, with a table of stats by chapter and a list of warnings](images/stat-tracker.png)

**What it reads.** Status sheets (`stats`), `levelup`, `skill`, `item` and `system` boxes. Name the character with the box title (` ```stats Wren Tolliver `) or a `Character: Wren Tolliver` row. A box with no name belongs to the character named most recently, and a first name such as "Wren" is matched to a single longer name that contains it. Changes can be written many ways:

| You write | It understands |
| --- | --- |
| `Strength: 12` | the value is now 12 |
| `Strength: +3`, `Gold: -20`, or a line `+3 Strength` | a change of +3 or -20 |
| `Strength: 15 (+3)` | now 15, which was a change of +3 |
| `Level: 4 -> 5` | from 4 to 5 |
| `New skill: Shadowstep`, or a `skill Shadowstep` box | a skill is gained |
| `Skills: Knots, Lockpick` | the skills the character has |
| `New item: Rope x2`, or an `item Brass Key` box | items are gained |
| `Used: Brass Key` (also `Lost`, `Consumed`) | an item is used up |
| `Inventory: Rope x2, Lamp` | what the character carries |

**What it warns about.** A number that is not the earlier value plus the changes in between (it shows the sum: `12 (ch 1) +3 (ch 2) = 15`), a level that goes down, an item that is used but was never gained (or used more times than gained), a skill that is listed but was never gained, and gold below zero. Things that go up and down all the time (HP, MP, XP, stamina) are shown but never warned about; change that list with `litrpg_tracker: {volatile: [hp, mp]}` in `book.yaml` or the master **Book defaults**.

**Use it.** Pick a character at the top. The table shows each value where it changes, with the change underneath in small type, and the value carried forward in grey; orange cells have a warning. **Open in editor** jumps to the line in the chapter; **Mark as fine** hides a warning. **Correct this...** (or the **Corrections and notes** box) records things that happened off the page: a stat set to a number at the start of a chapter, an item or skill gained, or a note. All of this is kept in `litrpg-tracker.yaml` next to `book.yaml`, which you can also edit by hand (`characters: {Wren Tolliver: [Wren]}` joins other names for one person).

**Leave a box out.** Put `track=off` after the box word: ` ```system track=off Keeper's Notice `. The box still appears in your book; only the tracker skips it.

From a terminal: `seriousbooks tracker book.yaml` (add `--character Wren`, `--warnings`, or `--fine ID`).

## Writing goals and streaks

The Dashboard has a **Writing goals** card. Set a daily goal, a weekly goal, or both (in words), and it shows how much you have written today and this week, how far you are from each goal, your streak of days that met the daily goal, and a small chart of new words per day for the last four weeks (darker bars are days that met the goal; the dashed line is the daily goal).

![The Writing goals card on the Dashboard](images/goals-dashboard.png)

**How "words written" is counted.** The toolkit notes the total word count of your chapters now and then: when the Dashboard opens, after a build, and when you save a chapter in the editor. The words written on a day are how much that total grew since the last note on an earlier day. Deleting text never counts as negative. Words typed in another program are counted the next time one of those moments happens. The notes are kept in `wordlog.json` next to `book.yaml`. Saved revisions (History) also count as notes.

**Streak.** The number of days in a row on which you met your daily goal. If today is not finished yet, the streak still counts up to yesterday, so it does not drop to zero in the morning. Without a daily goal there is no streak.

**Goals for every book.** Open **Change goals** in the card: **Save for this book** writes `word_goals: {daily: ..., weekly: ...}` to `book.yaml`; **Save as master default** makes it the default for every book (precedence: the book's own goal, then the master default, then none). A week starts on Monday.

From a terminal: `seriousbooks goals book.yaml` (set goals with `--daily 1000 --weekly 5000`; 0 removes one).

## Reader stats: your Royal Road numbers over time

**Reader stats** (under Book) is a log of your Royal Road numbers: total views, average views, followers, favorites, ratings, pages and overall score. **You type or paste them in yourself.** The toolkit never signs in to Royal Road and never contacts it.

![The Reader stats page with charts for each number and the change since the previous entry](images/reader-stats.png)

1. On your fiction's page on Royal Road, copy the statistics panel, and paste it into **Paste the statistics here**. Press **Read the numbers from it**; the boxes fill in, and you check them. You can also just type the numbers.
2. Check the **Date** (today is filled in) and add a **Note** if you like, then press **Save entry**. An entry for a date you already have updates that date.

Each number gets a card with its latest value, how much it changed since the previous entry (and the percentage) and a small chart over time. The table below lists every entry, and **delete** removes one. Numbers are kept in `royalroad-stats.csv` next to `book.yaml`, one row per date, so a spreadsheet can open it; **Export CSV** writes a copy to `output/` and **Import CSV** merges one (it needs a Date column and columns named like Views, Followers, Favorites).

The Dashboard has a **Royal Road stats** card with your latest views, followers and favorites, the change since last time and a small chart.

From a terminal: `seriousbooks rrstats book.yaml` shows the latest numbers; add some with `--views 1234 --followers 56 [--date 2026-12-07]`, read a pasted panel from a text file with `--paste-file FILE`, and use `--import-csv FILE` and `--export`.

## Story blocks: texts, letters and signs

Stories have more than narration: text messages, letters and notes, and signs. Write each one as a simple block and the toolkit draws it properly in the eBook, the paperback, Royal Road and other sites. You never touch HTML. In the chapter editor, pick one next to **Insert a LitRPG box or story block** and press **Insert** to get a sample to change.

![The chapter editor with the insert menu offering LitRPG boxes and story blocks](images/chapter-editor-box.png)

Like LitRPG boxes, a story block starts with three backticks and a word, and ends with three backticks (`:::` works too).

**Text messages.** The word is `chat` (or `sms`, `texts`, `dm`). Write `Name: message` lines.

````
```chat Wren and Hobb
Wren: The lamp is out. Did you do this?
Hobb (8:14 pm): No.
Hobb: Do not relight until the gull asks.
[8:15 pm]
Wren: Which gull?
```
````

- The words after `chat` are a heading. A line in square brackets, like `[8:15 pm]`, is a note in the middle ("two hours later").
- Text in brackets after a name, like `(8:14 pm)`, is a small time stamp.
- A line with no name continues the last sender.
- The first person is on the left and the second on the right. To choose, add `me=Wren`: that person's messages go on the right. For a name with a space, write `me="Mira Vance"`.
- Every message shows its sender's name in words, so it still makes sense for a screen reader and in black and white.

**Letters and notes.** The word is `letter` (or `note`, `memo`, `email`). Words after it are a date line. Separate paragraphs with a blank line. A last paragraph that starts with `--` is the signature.

````
```letter Tuesday evening
Dear Hobb,

The lamp is out.

-- Wren
```
````

**Signs and inscriptions.** The word is `sign` (or `inscription`, `plaque`, `banner`, `engraving`). Each line is centred in a frame. `---` draws a line. Add `style=box`, `double`, `console` or `plain` after the word to change the frame.

````
```sign Lamp Room Rules
NO LANTERNS PAST THE SECOND STEP
---
By order of the Marrow Bay Harbor Board
```
````

![A chapter in a dark-mode reader, with a letter, and a text conversation drawn as outlined bubbles](images/story-epub-2-dark.png)

**Where each one goes.**

| Place | What you get |
|---|---|
| eBook (EPUB) | Outlines only, no colours of their own, so they work on e-ink, sepia and dark mode. |
| Paperback PDF | Rounded outlines for messages, an indented letter, a framed sign. |
| Royal Road | A small table with its own colours for messages and signs, a block quote for letters. The preview shows "Nothing found" because nothing is removed by the cleaner. |
| AO3, Substack, Patreon | A plain block quote with bold names. |
| Scribble Hub, Wattpad and others | Simple lines such as `Wren: The lamp is out.` |

![The Royal Road dark theme preview with a letter and a text conversation as coloured rows](images/story-rr-dark.png)

Plain `letter` and `text` blocks from older versions keep working. A normal code block (for example one tagged `python`) is left alone.

## Grok features (optional)

Grok is optional. Every Grok button works only if you have set an xAI API key. Without a key, the toolkit shows a clear message and skips those steps. Local reviews, builds, covers, and typographic templates still work.

Grok never changes your book on its own. It writes a report or a draft file for you to read and decide what to do.

### Setting your API key

1. Create a key at [console.x.ai](https://console.x.ai).
2. On Windows, search the Start menu for **environment variables** and open **Edit environment variables for your account**.
3. Under **User variables**, click **New**. Set the name to `XAI_API_KEY` and the value to your key. Click **OK**.
4. Quit the toolkit completely (**Quit** in the sidebar, and close the tab if it is still open). Open it again from the Start menu or the Desktop shortcut, so it can see the new key.

The key is read from your environment only. The toolkit does not store it in the book folder or in the diagnostic log.

### The review

**Draft review (local checks)** does not need a key. **Draft review with Grok** adds timeline continuity and plot-hole notes, checked against your `reference` notes if you have them. The report is saved as `output/review-report.md`, and the Dashboard shows a short highlight list.

On a long book, Grok first summarizes each chapter, then checks continuity in batches of 12 chapters, then combines those checks. Up to three continuity batches can run at the same time. Chapter summaries and batch results are saved, so running the review again skips work that has not changed. If you want a clean run, tick **Start Grok review from scratch**.

### Drafts

On Build & tools, under **Grok drafts**:

- Store listing copy
- Blurb and back cover
- Chapter summaries and synopsis
- Series bible and characters

Each button writes a Markdown file in `output` for you to edit. A large series bible is built from cached chapter summaries in batches, then combined.

### The progress panel

While a review, a draft, a build, or a similar job is running, a progress panel appears above the Output log.

![A mid-run Grok review: an overall bar at 93 percent, a grid of finished chapter cells, and three continuity batch bars filling in, with the merge step still waiting](images/job-progress.png)

You will see:

- An overall bar with a percent and the time elapsed
- A compact grid of cells for chapter summaries (one cell per chapter)
- A small bar for each continuity batch or draft step, which fills as text arrives (it stops at 95% until that step actually finishes, so a long reply does not look “done” too early)

States are labeled, not just colored: waiting, running, done, skipped, or failed. Cached work is marked done. The Output log is still underneath and can be collapsed. You can leave the log closed and still watch the bars.

If a long Grok call is still thinking, the log also prints a “Still waiting on Grok...” line about every 30 seconds, with the time elapsed and how many characters have arrived so far.

### Costs and caching

Image generation and chat calls are billed by xAI, not by the toolkit. The toolkit does not add a fee. Check xAI's current prices before you run a large review or generate cover art.

To keep repeat costs down, the toolkit saves chapter summaries and continuity results in a cache folder inside `output` (`.grok-cache`). A second review of the same unchanged chapters can reuse that work. Tick **Start Grok review from scratch** when you want to ignore the cache. That cache is a working folder; it is not listed in **Files the toolkit made**.

Results are files for you to read. Nothing is applied to chapters automatically.

### The optional continuity model

By default, the continuity step of a Grok review uses the same model as the rest of the review (the default is `grok-4.7`, or whatever you set as `grok.model`).

If you want a different model for that one step only, open **Book settings**, find the **Grok** section, and choose a **Continuity model**. Leave it blank to keep the default. The names in the list come from [docs.x.ai](https://docs.x.ai/docs/models). This setting does not change chapter summaries or Grok drafts.

## LitRPG boxes

LitRPG books are full of system messages, status windows and quest boxes. In a chapter you write one simple block, and the toolkit draws it the right way for each place the chapter goes. You do not touch any HTML.

Write a fenced block. The word after the three backticks says what kind of box it is, and you can add a title after it:

````text
```quest Goblin Hunt
Objective: Clear the cellar
Reward: 50 XP
You have accepted the quest.
```
````

- **Kinds:** `system` (also `sys`, `notification`), `stats` (also `sheet`, `status`), `quest`, `levelup` (also `level-up`), `skill`, `item`. A plain code block such as ` ```python ` is left alone.
- **Title:** after the kind (` ```quest Goblin Hunt `), or on the first line of the box, or as `# Title` or `[Title]`. `quest`, `levelup`, `skill` and `item` get a title like "Quest" if you give none.
- **Lines:** `Key: Value` becomes a row (label left, value right on Royal Road). A line with no colon is a centered message. A line starting with `- ` is a bullet. A line of `---` is a divider.
- **Colons without three backticks:** `:::quest Goblin Hunt` ... `:::` works the same way. Use it in Word files, where backticks can be awkward. In a `.docx`, type the opening line, each box line as its own paragraph, and the closing line (`:::` or three backticks) as the last paragraph. Plain `.txt` chapters work too.
- **One-off look:** add `style=double` (or `box`, `console`, `plain`) after the kind to change a single box, for example ` ```system style=console `.

![A chapter in the toolkit editor with the Insert a LitRPG box menu above it](images/chapter-editor-box.png)

In the chapter editor, pick a kind next to **Insert a LitRPG box or story block** and click **Insert**. A sample box appears at your cursor, ready to edit.

### How a box looks

- **EPUB:** a thin frame around the box. It never forces a text colour, so it reads well on e-ink, on a sepia page and in a dark-mode reader. It is a labelled group for screen readers, and the EPUB still passes epubcheck.
- **Paperback PDF:** a framed table in black and white that stays on one page when it can.
- **Royal Road:** a small table with its own background and text colours. Royal Road removes classes and most CSS when you save a chapter, but it keeps inline background and text colours. The boxes use mid-tone backgrounds with soft off-white text, which stays readable in both of Royal Road's themes. Royal Road draws its own table border, so there is none to lose.
- **AO3, Substack, Patreon:** a plain block quote with bold labels.
- **Scribble Hub, Wattpad and other plain-text sites:** a few lines such as `[ Goblin Hunt ]`, then `Objective: Clear the cellar`.

![An EPUB chapter showing a system box and a quest box](images/epub-statbox-light.png)

### Choosing the default look

Open **Typography** and choose a **LitRPG box style**, then **Save typography**. The choices are **box** (thin frame, the default), **double** (double-line frame), **console** (dashed frame, monospaced font in the EPUB) and **plain** (a rule down the left). In `book.yaml` it is:

```yaml
litrpg:
  box_style: double        # box | double | console | plain
  royalroad_width: 80      # Royal Road table width, percent of the page
```

### Saved box styles (your own looks)

Want your quest boxes to be ember red, or your signs to look like old wood? Name a look once and reuse it. Open **Typography**, find **Saved box styles**, type a name (for example `ember`) and press **Add style**. Choose a **Frame** for the eBook and paperback, and a **Background** colour for Royal Road and for pictures. Leave **Choose title bar and text colours for me** ticked and the toolkit picks a text colour that is easy to read. Changes save as you make them.

![The Saved box styles section on the Typography page, with one style called ember](images/box-styles.png)

Then use it by name, after the box word:

````
```quest style=ember Relight the Lamp
Objective: Find the keeper
```
````

The look works on LitRPG boxes and on signs. If a chapter uses a name that has not been saved, the build shows a plain warning and uses the default look. If a text colour would be hard to read on its background, the toolkit says so and does not save it. In `book.yaml` it is:

```yaml
litrpg:
  styles:
    ember:
      frame: double      # box | double | console | plain (the eBook and paperback outline)
      bg: "#6a2418"      # Royal Road and pictures; bar: and fg: are optional
```

### Save a box as a picture

Any LitRPG box or story block can be saved as a picture (PNG) for Patreon, a social post or a newsletter. On the **Serial** page press **Preview** on a chapter, then scroll to **Save a box as a picture**. Choose the page colour behind it (dark, light or transparent) and a width, then press **Save as picture** next to the box you want. The picture appears on the page and is saved in `output/pictures` in your book folder. Nothing is uploaded.

![The Save a box as a picture panel under a Royal Road preview, with a text conversation drawn as a picture](images/png-export.png)

From a terminal: `seriousbooks box-png book.yaml --chapter 2 --list` shows the boxes in a chapter, and `seriousbooks box-png book.yaml --chapter 2 --box 1 --width 1080` makes one picture (leave out `--box` for all of them). Pictures use the same colours as Royal Road (or your saved style) and the fonts that come with the toolkit.


## Serial

**Serial** is for web-serial sites. The toolkit never posts for you. You copy a chapter and paste it into the site's own editor, and you use the site's own scheduler.

![The Serial page set to Royal Road, with Copy chapter, Copy title, and Copy author note on each sample chapter](images/serial.png)

Pick a **Platform** at the top. The help line under the buttons changes with the site.

- **Royal Road** — **Copy chapter** places clean HTML on the clipboard, so you can paste into Royal Road's HTML editor. The site's own tip is to use the editor's “clean paste” option if paragraph spacing looks wrong. You can also generate a schedule and export files.
- **Scribble Hub** — the editor has no HTML source mode, so **Copy chapter** gives you plain text, ready to paste.

On Royal Road and the other HTML sites, each chapter also has a **Preview** button (see below). Each chapter also has **Copy title** and, when you have one, **Copy author note**. After a successful copy, the button reads **Copied** for a moment.

### Preview on Royal Road

**Preview on Royal Road** shows the same HTML as **Copy chapter**, the way Royal Road's chapter page is likely to show it after its cleaner has run on save.

![The Royal Road preview in the light theme, showing a system box](images/rr-preview-light.png)

- **Light theme** and **Dark theme** switch the page. **Phone width** shows a narrow phone-sized page.
- **What Royal Road would change** lists things Royal Road removes (classes, ids, border and shadow CSS, scripts), things it overrides (table borders), and things worth checking (pure white or black text colours that its themes swap, text that is hard to read on its background, tables wider than a phone).
- The boxes the toolkit makes show "Nothing found". A hand-written HTML block in a chapter is where you will see notes.

![The preview listing what Royal Road would remove from a hand-made HTML box](images/rr-preview-flags.png)

![The Royal Road preview in the dark theme at phone width](images/rr-preview-mobile.png)

**This is an approximation.** It is built from Royal Road's own guides and what authors report on its forums, and the site can change at any time. Before you publish, paste the chapter into a draft on Royal Road and use its own Preview. Nothing is posted from this toolkit.

**Generate schedule and calendar** writes a schedule you can follow. **Export** writes paste-ready files into `output`. **Nothing is posted from this toolkit.**

## History and backups

**History** is how you look back at earlier versions of the book, compare two points, or restore a file.

![The History page: a table of revisions, newest first, with the word-count change in green or red, and a rendered comparison of a revision with the current files](images/history-table-diff.png)

- The page opens with a **table of revisions**, newest first, showing the date, version, build, words, word-count change (green when you added words, red when you removed some), message and Git commit. Click a column heading to sort. **Compare with now** on a row fills in the Compare box and shows what changed between that revision and the current files.
- **Show diff** in the Compare box compares two revisions, or a revision to your current working files (`working`). The result is a table of the files that differ, then each chapter's text with removed words struck through in red and added words highlighted in green; **Line diff** shows the plain line-by-line diff. Nothing is printed as raw Markdown into the output log any more. The command-line `seriousbooks history` and `seriousbooks diff A B` still print Markdown tables and reports.
- **Restore** puts a revision back. A safety snapshot is taken first, so you can undo a restore with another restore. You can restore the whole project or only one file.

**Backup now** on Build & tools zips the project (not the `output` folder, previous backups, or secrets) into `backups`. The newest backups are kept (20 by default). This is a good habit before a big restore or a risky edit.

A **Record revision** button takes a named snapshot when you want one, even if you have not just built the book.

## The diagnostic log

If something goes wrong, the diagnostic log is the first place to look. It records what you ran, how long it took, and any error. It does not store your API key or your book text.

![The About page, showing the version number, a Contact the author card with links to X, Instagram, GitHub, the issue tracker and email, the update checkbox, and the diagnostic log with Open log and Copy log for support](images/about-contact.png)

The **Contact the author** card on this page lists X, Instagram, GitHub and the issue tracker for bugs and feature requests. These links open in your normal web browser.

On the **About** page you will find:

- **Open log** — opens the log file in your usual text app
- **Copy log for support** — copies the last 200 lines, ready to paste into a bug report

On Windows the log is usually `C:\Users\YourName\seriousbooks\logs\seriousbooks.log`.

Please attach that file, or paste those last 200 lines, when you open a bug report.

## Troubleshooting

**Windows would not run the installer.** If you see a warning that the file came from the internet, click **More info** and then **Run anyway**. You can open `Install-SeriousBooks.bat` in Notepad first and read it.

**I set `XAI_API_KEY` but the toolkit still says it is not set.** Quit the app completely (**Quit**, then close the tab). Open it again from the Start menu or the Desktop shortcut. The toolkit that was already running cannot see a key you added after it started.

**A button seems stuck, or two things will not run at once.** Only one job runs at a time. Watch the progress panel and the Output log. When the job finishes, the buttons work again.

**A Grok review or draft sits on “Asking Grok…” for a long time.** That can be normal on a long book. Watch the progress panel and the “Still waiting on Grok...” lines. Continuity checks can take several minutes per batch. If the call really times out, the message is in plain language and does not blame your internet unless the connection itself failed. Chapter summaries are saved, so running the review again is usually faster.

**The cover check warns that the cover is too short.** KDP's ideal is 1600×2560. Use **Fix this** on the Dashboard (or the Cover page) to make a taller copy. The original file stays in the folder. Rebuild the EPUB after you choose **Use this cover**.

**I closed the browser tab and thought the app was still running.** Closing the last tab stops the app after a few seconds (or after a job that is already running finishes). You can also click **Quit**. Opening the app again while it is already running brings back the existing window, instead of starting a second copy.

**I cannot find my book.** Look in `C:\Users\YourName\seriousbooks`, or in the folder you chose in **Projects**. Each book is a folder with `book.yaml` and a `chapters` folder. The `_master` folder is your shared author info, not a book.

**Uninstall deleted the program but I still have questions about my files.** Uninstall does not delete your books or `_master`. Those folders stay where they were.

**I need to send a bug report.** Use **About** → **Copy log for support**, and say what you clicked and what you expected. Please do not send unpublished manuscript text, API keys, or personal data.

**I use a Mac or Linux.** See the short notes below, and the [README](../README.md) install section.

## Mac and Linux

The same app is available on a Mac and on Linux. The features in this guide are the same.

- **Mac:** download [Install-SeriousBooks.zip](https://github.com/SeriousYes/seriousbooks-toolkit/raw/master/install/mac/Install-SeriousBooks.zip), unzip it, and double-click **Install-SeriousBooks.command**. The first time, macOS may ask you to right-click the file, choose **Open**, then **Open** again.
- **Linux (or a Mac terminal):** see the [README](../README.md#linux-or-mac-from-a-terminal) for the install script.
- **With Python (pip):** if you already have Python 3.10 or newer, you can install from [PyPI](https://pypi.org/project/seriousbooks-toolkit/) with `pip install seriousbooks-toolkit`, then open the app with `seriousbooks gui`. To update, run `pip install --upgrade seriousbooks-toolkit`.

To update the Mac or Linux installer, run the installer again. If the toolkit is open, the updater closes it, updates, and opens it again.

---

SeriousBooks Toolkit is free and MIT licensed, copyright Yes Serious. Optional donations and the full technical reference live in the [README](../README.md).

## Contact

To reach the author, Yes Serious: X [@Seriousyes](https://x.com/Seriousyes), Instagram [@yes.serious](https://www.instagram.com/yes.serious/), GitHub [github.com/SeriousYes](https://github.com/SeriousYes), email [seriousyes&#64;mail.grokbot.com](mailto:seriousyes@mail.grokbot.com). For bugs and feature requests use [the issue tracker](https://github.com/SeriousYes/seriousbooks-toolkit/issues). Help pages are on the [wiki](https://github.com/SeriousYes/seriousbooks-toolkit/wiki). To say hi or share feedback, use the [Discussions](https://github.com/SeriousYes/seriousbooks-toolkit/discussions). You can also chat on Discord (SeriousServer) at [https://discord.gg/JqnUaGYPZG](https://discord.gg/JqnUaGYPZG). The same links are on the GUI **About** page under **Contact the author**. Links open in your normal web browser.
